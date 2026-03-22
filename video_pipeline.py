"""
影视短剧人物识别与出场时段提取系统 Video Person Recognition & Appearance Timeline Extraction System

Pipeline:
1. 视频抽帧
2. 人脸检测（YuNet DNN + Haar fallback）
3. Face Embedding（SFace深度特征 + 传统特征fallback）
4. MOT多目标跟踪
5. Track-to-Person匹配（Embedding + LLM全量验证）
6. 时间段合并与输出
"""

import os
import cv2
import json
import time
import base64
import csv
import re
import logging
import numpy as np
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional, Tuple, Any
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import defaultdict
import urllib.request
import urllib.error
import threading
import hashlib
import shutil

# Load .env
from pathlib import Path as P
env_path = P(__file__).parent / '.env'
if env_path.exists():
    with open(env_path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                k, v = line.split('=', 1)
                os.environ.setdefault(k.strip(), v.strip())

# ─────────────────────────────────────────────────────
# Config
# ─────────────────────────────────────────────────────
class Config:
    MLLM_PROVIDER       = os.getenv('MLLM_PROVIDER', '').strip().lower()
    MLLM_API_KEY        = os.getenv('MLLM_API_KEY', os.getenv('MOONSHOT_API_KEY', '')).strip()
    MLLM_BASE_URL       = os.getenv('MLLM_BASE_URL', os.getenv('MOONSHOT_BASE_URL', '')).strip()
    MLLM_MODEL          = os.getenv('MLLM_ARBITRATOR_MODEL', os.getenv('MOONSHOT_MODEL', '')).strip()
    MLLM_TIMEOUT_SEC    = int(os.getenv('MLLM_TIMEOUT_SEC', '120'))

    ANTHROPIC_API_KEY   = os.getenv('ANTHROPIC_API_KEY', '')
    LLM_MODEL           = os.getenv('LLM_MODEL', 'claude-sonnet-4-20250514')
    LLM_MAX_TOKENS      = int(os.getenv('LLM_MAX_TOKENS', '2000'))

    FRAME_SAMPLE_INTERVAL = int(os.getenv('FRAME_SAMPLE_INTERVAL', '5'))
    FACE_CONF_THRESH      = float(os.getenv('FACE_CONFIDENCE_THRESHOLD', '0.4'))   # lower to catch more faces
    EMB_HIGH_CONF         = float(os.getenv('EMBEDDING_HIGH_CONF', '0.40'))
    EMB_LOW_CONF          = float(os.getenv('EMBEDDING_LOW_CONF', '0.25'))

    IOU_THRESHOLD = float(os.getenv('IOU_THRESHOLD', '0.2'))
    MAX_AGE       = int(os.getenv('MAX_AGE', '50'))
    MIN_HITS      = int(os.getenv('MIN_HITS', '2'))

    MAX_WORKERS = int(os.getenv('MAX_WORKERS', '4'))
    BATCH_SIZE  = int(os.getenv('BATCH_SIZE', '10'))
    # No limit on LLM calls — accuracy first
    MAX_LLM_TRACK_CALLS = int(os.getenv('MAX_LLM_TRACK_CALLS', '999999'))
    MIN_TRACK_FRAMES_FOR_LLM = int(os.getenv('MIN_TRACK_FRAMES_FOR_LLM', '2'))
    LLM_RETRY_COUNT = int(os.getenv('LLM_RETRY_COUNT', '3'))
    LLM_RETRY_DELAY = float(os.getenv('LLM_RETRY_DELAY', '2.0'))

    # Track merging
    TRACK_MERGE_THRESH = float(os.getenv('TRACK_MERGE_THRESH', '0.65'))

    # Model paths
    MODELS_DIR = str(os.getenv('MODELS_DIR', str(P(__file__).parent / 'models')))
    YUNET_MODEL = 'face_detection_yunet_2023mar.onnx'
    SFACE_MODEL = 'face_recognition_sface_2021dec.onnx'

# ─────────────────────────────────────────────────────
# Logging
# ─────────────────────────────────────────────────────
LOG_DIR = Path(os.getenv('PIPELINE_LOG_DIR', str(Path(__file__).parent / 'logs')))
LOG_DIR.mkdir(parents=True, exist_ok=True)
log_handlers = [logging.StreamHandler()]
try:
    log_handlers.append(logging.FileHandler(LOG_DIR / 'pipeline.log', encoding='utf-8'))
except OSError as exc:
    print(f"Warning: cannot open pipeline log file: {exc}")

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=log_handlers
)
logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────
# Data Structures
# ─────────────────────────────────────────────────────
@dataclass
class Detection:
    frame_idx: int
    timestamp_ms: int
    bbox: List[int]       # [x1, y1, x2, y2]
    confidence: float
    face_crop: Optional[np.ndarray] = None
    body_crop: Optional[np.ndarray] = None
    embedding: Optional[np.ndarray] = None
    face_aligned: Optional[np.ndarray] = None  # aligned face for SFace

@dataclass
class Track:
    track_id: int
    detections: List[Detection] = field(default_factory=list)
    person_id: Optional[str] = None
    assign_confidence: float = 0.0
    assign_method: str = ''

@dataclass
class AppearanceSegment:
    start_frame: int
    end_frame: int
    start_ms: int
    end_ms: int
    frame_count: int
    duration_ms: int

# ─────────────────────────────────────────────────────
# 1. Face Detector (YuNet DNN primary, Haar fallback)
# ─────────────────────────────────────────────────────
class FaceDetector:
    def __init__(self):
        self.detector_type = None
        self.yunet = None
        self.cascade_front = None
        self.cascade_profile = None
        self._last_size = (0, 0)
        self._init_detector()

    def _init_detector(self):
        # Try YuNet DNN first (much more accurate)
        yunet_path = os.path.join(Config.MODELS_DIR, Config.YUNET_MODEL)
        if os.path.exists(yunet_path):
            try:
                self.yunet = cv2.FaceDetectorYN.create(
                    yunet_path, '', (320, 320),
                    score_threshold=Config.FACE_CONF_THRESH,
                    nms_threshold=0.3,
                    top_k=5000
                )
                self.detector_type = 'yunet'
                logger.info("Using YuNet DNN face detector (high accuracy)")
                return
            except Exception as e:
                logger.warning(f"YuNet init failed: {e}, falling back to Haar")

        # Fallback: Haar Cascade
        cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
        profile_path = cv2.data.haarcascades + 'haarcascade_profileface.xml'
        if os.path.exists(cascade_path):
            self.cascade_front = cv2.CascadeClassifier(cascade_path)
            self.cascade_profile = cv2.CascadeClassifier(profile_path) if os.path.exists(profile_path) else None
            self.detector_type = 'haar'
            logger.info("Using Haar Cascade face detector (fallback)")
        else:
            self.detector_type = 'none'
            logger.warning("No face detector available")

    def detect(self, frame: np.ndarray) -> Tuple[List[List[int]], Optional[np.ndarray]]:
        """Returns (list of [x1,y1,x2,y2] bboxes, raw_faces_matrix_for_sface_or_None)"""
        if self.detector_type == 'yunet':
            return self._detect_yunet(frame)
        elif self.detector_type == 'haar':
            return self._detect_haar(frame), None
        return [], None

    def _detect_yunet(self, frame: np.ndarray) -> Tuple[List[List[int]], Optional[np.ndarray]]:
        h, w = frame.shape[:2]
        if (w, h) != self._last_size:
            self.yunet.setInputSize((w, h))
            self._last_size = (w, h)

        success, faces = self.yunet.detect(frame)
        if faces is None or len(faces) == 0:
            return [], None

        bboxes = []
        for face in faces:
            x1, y1, fw, fh = int(face[0]), int(face[1]), int(face[2]), int(face[3])
            x2, y2 = x1 + fw, y1 + fh
            # Clamp
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(w, x2), min(h, y2)
            if x2 > x1 and y2 > y1:
                bboxes.append([x1, y1, x2, y2])
        return bboxes, faces

    def _detect_haar(self, frame: np.ndarray) -> List[List[int]]:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.equalizeHist(gray)
        faces = []

        detections = self.cascade_front.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=4,
            minSize=(30, 30), flags=cv2.CASCADE_SCALE_IMAGE
        )
        if len(detections) > 0:
            for (x, y, w, h) in detections:
                faces.append([x, y, x+w, y+h])

        if self.cascade_profile is not None:
            pdetections = self.cascade_profile.detectMultiScale(
                gray, scaleFactor=1.1, minNeighbors=4, minSize=(30, 30)
            )
            if len(pdetections) > 0:
                for (x, y, w, h) in pdetections:
                    bbox = [x, y, x+w, y+h]
                    if not self._is_duplicate(bbox, faces):
                        faces.append(bbox)
        return faces

    def _is_duplicate(self, bbox, existing, iou_thresh=0.3):
        for ex in existing:
            if self._iou(bbox, ex) > iou_thresh:
                return True
        return False

    @staticmethod
    def _iou(a, b):
        xi1, yi1 = max(a[0], b[0]), max(a[1], b[1])
        xi2, yi2 = min(a[2], b[2]), min(a[3], b[3])
        inter = max(0, xi2-xi1) * max(0, yi2-yi1)
        ua = (a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - inter
        return inter / ua if ua > 0 else 0

# ─────────────────────────────────────────────────────
# 2. Person Detector (body - HOG)
# ─────────────────────────────────────────────────────
class PersonDetector:
    def __init__(self):
        self.hog = cv2.HOGDescriptor()
        self.hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())
        logger.info("Using HOG person detector")

    def detect(self, frame: np.ndarray) -> List[List[int]]:
        h, w = frame.shape[:2]
        scale = min(1.0, 640 / max(h, w))
        small = cv2.resize(frame, (int(w*scale), int(h*scale)))
        rects, _ = self.hog.detectMultiScale(
            small, winStride=(8,8), padding=(4,4), scale=1.05
        )
        results = []
        if len(rects) > 0:
            for (x, y, bw, bh) in rects:
                x1 = int(x / scale)
                y1 = int(y / scale)
                x2 = int((x+bw) / scale)
                y2 = int((y+bh) / scale)
                results.append([x1, y1, x2, y2])
        return results

# ─────────────────────────────────────────────────────
# 3. Embedding Extractor (SFace primary, Color+HOG+LBP fallback)
# ─────────────────────────────────────────────────────
class EmbeddingExtractor:
    def __init__(self):
        self.sface = None
        sface_path = os.path.join(Config.MODELS_DIR, Config.SFACE_MODEL)
        if os.path.exists(sface_path):
            try:
                self.sface = cv2.FaceRecognizerSF.create(sface_path, '')
                logger.info("Using SFace deep face recognizer (high accuracy)")
            except Exception as e:
                logger.warning(f"SFace init failed: {e}, using traditional features")
        else:
            logger.info("SFace model not found, using traditional features")

    def extract_sface(self, frame: np.ndarray, face_info: np.ndarray) -> Optional[np.ndarray]:
        """Extract SFace embedding using aligned face. face_info is one row from YuNet output."""
        if self.sface is None or frame is None or face_info is None:
            return None
        try:
            aligned = self.sface.alignCrop(frame, face_info)
            embedding = self.sface.feature(aligned)
            return embedding.flatten()
        except Exception as e:
            logger.debug(f"SFace extraction failed: {e}")
            return None

    def extract(self, crop: np.ndarray) -> Optional[np.ndarray]:
        """Extract traditional visual embedding from face/body crop (fallback)"""
        if crop is None or crop.size == 0:
            return None
        try:
            crop = cv2.resize(crop, (64, 64))
            features = []

            # 1. Color histogram (HSV)
            hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
            for c in range(3):
                hist = cv2.calcHist([hsv], [c], None, [32], [0, 256])
                features.append(hist.flatten())

            # 2. HOG features
            gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            hog = cv2.HOGDescriptor((64,64),(16,16),(8,8),(8,8),9)
            hog_feat = hog.compute(gray)
            features.append(hog_feat.flatten()[:128])

            # 3. LBP-like texture
            lbp = self._lbp(gray)
            hist_lbp = cv2.calcHist([lbp], [0], None, [32], [0, 256])
            features.append(hist_lbp.flatten())

            vec = np.concatenate(features).astype(np.float32)
            norm = np.linalg.norm(vec)
            return vec / norm if norm > 0 else vec
        except Exception as e:
            logger.debug(f"Embedding extraction failed: {e}")
            return None

    @staticmethod
    def _lbp(gray: np.ndarray) -> np.ndarray:
        h, w = gray.shape
        lbp = np.zeros((h, w), dtype=np.uint8)
        neighbors = [(-1,-1),(-1,0),(-1,1),(0,1),(1,1),(1,0),(1,-1),(0,-1)]
        g = gray.astype(np.int16)
        for i, (dy, dx) in enumerate(neighbors):
            shifted = np.roll(np.roll(g, dy, axis=0), dx, axis=1)
            lbp += ((g >= shifted).astype(np.uint8) << i)
        return lbp

    def cosine_similarity(self, a: np.ndarray, b: np.ndarray) -> float:
        if a is None or b is None:
            return 0.0
        if a.shape != b.shape:
            return 0.0
        denom = (np.linalg.norm(a) * np.linalg.norm(b))
        return float(np.dot(a, b) / denom) if denom > 0 else 0.0

    def sface_match(self, emb_a: np.ndarray, emb_b: np.ndarray) -> float:
        """Use SFace's built-in matching (cosine similarity). Returns score in [-1, 1]."""
        if self.sface is None or emb_a is None or emb_b is None:
            return 0.0
        try:
            a = emb_a.reshape(1, -1)
            b = emb_b.reshape(1, -1)
            score = self.sface.match(a, b, cv2.FaceRecognizerSF_FR_COSINE)
            return float(score)
        except Exception:
            return 0.0


# ─────────────────────────────────────────────────────
# 4. Person Library
# ─────────────────────────────────────────────────────
class PersonLibrary:
    def __init__(self, library_dir: str, extractor: EmbeddingExtractor, face_detector: FaceDetector = None):
        self.library_dir = Path(library_dir)
        self.extractor = extractor
        self.face_detector = face_detector
        self.person_manifest: Dict[str, Dict[str, Any]] = {}
        self.persons: Dict[str, Dict] = {}  # person_id -> {embeddings, sface_embeddings, meta, ref_images}
        self._load()

    def _load(self):
        if not self.library_dir.exists():
            logger.warning(f"Person library directory not found: {self.library_dir}")
            return

        self.person_manifest = self._load_manifest()
        person_dirs = self._discover_person_dirs()

        for person_dir in person_dirs:
            person_id = person_dir.name

            meta = {'person_id': person_id, 'name': person_id}
            if person_id in self.person_manifest:
                meta.update(self.person_manifest[person_id])

            meta_path = person_dir / 'meta.json'
            if meta_path.exists():
                try:
                    with open(meta_path, encoding='utf-8') as f:
                        meta.update(json.load(f))
                except Exception as e:
                    logger.warning(f"Failed to read meta for {person_id}: {e}")

            if not meta.get('name'):
                meta['name'] = meta.get('person_name') or person_id

            embeddings: List[np.ndarray] = []
            sface_embeddings: List[np.ndarray] = []
            ref_images = []
            for img_path in self._collect_person_images(person_dir):
                img = cv2.imread(str(img_path))
                if img is None:
                    continue

                # Try SFace embedding via YuNet detection
                if self.extractor.sface is not None and self.face_detector is not None:
                    bboxes, raw_faces = self.face_detector.detect(img)
                    if raw_faces is not None and len(raw_faces) > 0:
                        sface_emb = self.extractor.extract_sface(img, raw_faces[0])
                        if sface_emb is not None:
                            sface_embeddings.append(sface_emb)

                # Traditional embedding (always compute as fallback)
                emb = self.extractor.extract(img)
                if emb is not None:
                    embeddings.append(emb)
                ref_images.append(str(img_path))

            if embeddings or sface_embeddings or ref_images:
                self.persons[person_id] = {
                    'meta': meta,
                    'embeddings': embeddings,
                    'sface_embeddings': sface_embeddings,
                    'ref_images': ref_images
                }
                logger.info(f"Loaded person: {person_id} ({meta.get('name')}) - "
                           f"{len(ref_images)} refs, {len(sface_embeddings)} sface, {len(embeddings)} trad embeddings")

        logger.info(f"Person library loaded: {len(self.persons)} persons")

    def _load_manifest(self) -> Dict[str, Dict[str, Any]]:
        manifest_map: Dict[str, Dict[str, Any]] = {}
        # Support both naming conventions
        for json_name in ('person_manifest.json', 'library_config.json'):
            json_path = self.library_dir / json_name
            if json_path.exists():
                try:
                    with open(json_path, encoding='utf-8') as f:
                        data = json.load(f)
                    for item in data.get('persons', []):
                        person_id = item.get('person_id')
                        if not person_id:
                            continue
                        manifest_map[person_id] = {
                            'person_id': person_id,
                            'name': item.get('person_name') or item.get('name') or person_id,
                            'alias': item.get('alias', ''),
                            'notes': item.get('notes', '')
                        }
                    logger.info(f"Loaded manifest from {json_name}: {len(manifest_map)} persons")
                except Exception as e:
                    logger.warning(f"Failed to read {json_name}: {e}")
                break

        for csv_name in ('person_manifest.csv', 'library_config.csv'):
            csv_path = self.library_dir / csv_name
            if csv_path.exists():
                try:
                    with open(csv_path, encoding='utf-8-sig', newline='') as f:
                        reader = csv.DictReader(f)
                        for row in reader:
                            person_id = (row.get('person_id') or '').strip()
                            if not person_id:
                                continue
                            manifest_map.setdefault(person_id, {})
                            manifest_map[person_id].update({
                                'person_id': person_id,
                                'name': (row.get('person_name') or row.get('name') or person_id).strip(),
                                'alias': (row.get('alias') or '').strip(),
                                'notes': (row.get('notes') or '').strip()
                            })
                    logger.info(f"Loaded CSV manifest from {csv_name}")
                except Exception as e:
                    logger.warning(f"Failed to read {csv_name}: {e}")
                break

        return manifest_map

    def _discover_person_dirs(self) -> List[Path]:
        persons_root = self.library_dir / 'persons'
        if persons_root.exists() and persons_root.is_dir():
            return [p for p in sorted(persons_root.iterdir()) if p.is_dir()]
        person_dirs = []
        for p in sorted(self.library_dir.iterdir()):
            if not p.is_dir():
                continue
            if p.name.lower() in {'frames', 'tracks', 'results', '__pycache__'}:
                continue
            person_dirs.append(p)
        return person_dirs

    def _collect_person_images(self, person_dir: Path) -> List[Path]:
        exts = ('*.jpg', '*.jpeg', '*.png', '*.bmp', '*.webp')
        candidate_roots = [person_dir, person_dir / 'images']
        image_paths: List[Path] = []
        for root in candidate_roots:
            if not root.exists() or not root.is_dir():
                continue
            for pattern in exts:
                image_paths.extend(sorted(root.glob(pattern)))
        unique = []
        seen = set()
        for p in image_paths:
            key = str(p.resolve()).lower()
            if key in seen:
                continue
            seen.add(key)
            unique.append(p)
        return unique

    def match_embedding(self, query_emb: np.ndarray, use_sface: bool = False) -> Tuple[str, float]:
        """Returns (person_id, confidence). person_id='unknown' if no match."""
        if query_emb is None or not self.persons:
            return 'unknown', 0.0

        emb_key = 'sface_embeddings' if use_sface else 'embeddings'
        best_pid, best_score = 'unknown', 0.0
        for pid, pdata in self.persons.items():
            ref_embs = pdata.get(emb_key, [])
            if not ref_embs:
                continue

            if use_sface and self.extractor.sface is not None:
                sims = [self.extractor.sface_match(query_emb, ref_emb) for ref_emb in ref_embs]
            else:
                sims = [self.extractor.cosine_similarity(query_emb, ref_emb) for ref_emb in ref_embs]

            score = float(np.mean(sorted(sims)[-3:])) if sims else 0.0
            if score > best_score:
                best_score = score
                best_pid = pid

        return (best_pid, best_score) if best_score > 0.2 else ('unknown', best_score)

    def get_ref_images(self, person_id: str) -> List[str]:
        return self.persons.get(person_id, {}).get('ref_images', [])

    def all_person_ids(self) -> List[str]:
        return list(self.persons.keys())

    def get_person_name(self, person_id: str) -> str:
        pdata = self.persons.get(person_id)
        if pdata:
            return pdata.get('meta', {}).get('name', person_id)
        return person_id

    def expand_gallery(self, person_id: str, face_crop: Optional[np.ndarray],
                       sface_emb: Optional[np.ndarray], trad_emb: Optional[np.ndarray],
                       max_refs: int = 8):
        """Add high-confidence detection crops/embeddings as additional references.

        This dramatically improves matching by capturing diverse angles, lighting,
        and expressions — enterprise-level systems typically use 5-20 references.
        """
        pdata = self.persons.get(person_id)
        if pdata is None:
            return

        if sface_emb is not None and len(pdata.get('sface_embeddings', [])) < max_refs:
            # Only add if sufficiently different from existing references (diversity)
            existing = pdata.get('sface_embeddings', [])
            is_novel = True
            for ref in existing:
                sim = self.extractor.sface_match(sface_emb, ref) if self.extractor.sface else 0.0
                if sim > 0.85:  # too similar to existing, skip
                    is_novel = False
                    break
            if is_novel:
                pdata['sface_embeddings'].append(sface_emb)

        if trad_emb is not None and len(pdata.get('embeddings', [])) < max_refs:
            existing = pdata.get('embeddings', [])
            is_novel = True
            for ref in existing:
                if ref.shape == trad_emb.shape:
                    sim = self.extractor.cosine_similarity(trad_emb, ref)
                    if sim > 0.85:
                        is_novel = False
                        break
            if is_novel:
                pdata['embeddings'].append(trad_emb)


# ─────────────────────────────────────────────────────
# 5. MOT Tracker (IoU-based SORT-lite)
# ─────────────────────────────────────────────────────
class MOTTracker:
    def __init__(self, iou_thresh=0.2, max_age=50, min_hits=2):
        self.iou_thresh = iou_thresh
        self.max_age = max_age
        self.min_hits = min_hits
        self.tracks: Dict[int, dict] = {}
        self.next_id = 1
        self.frame_count = 0

    def update(self, detections: List[Detection]) -> List[Tuple[int, Detection]]:
        self.frame_count += 1
        if not self.tracks:
            assigned_results = []
            for det in detections:
                tid = self._create_track(det)
                assigned_results.append((tid, det))
            return assigned_results

        track_ids = list(self.tracks.keys())
        if not detections:
            for tid in track_ids:
                self.tracks[tid]['age'] += 1
            self.tracks = {tid: t for tid, t in self.tracks.items() if t['age'] <= self.max_age}
            return []

        if not track_ids:
            assigned_results = []
            for det in detections:
                tid = self._create_track(det)
                assigned_results.append((tid, det))
            return assigned_results

        iou_matrix = np.zeros((len(track_ids), len(detections)))
        for i, tid in enumerate(track_ids):
            for j, det in enumerate(detections):
                iou_matrix[i, j] = self._iou(self.tracks[tid]['last_det'].bbox, det.bbox)

        matched_t, matched_d = self._hungarian_match(iou_matrix, thresh=self.iou_thresh)

        assigned_results = []
        for ti, di in zip(matched_t, matched_d):
            tid = track_ids[ti]
            self.tracks[tid]['last_det'] = detections[di]
            self.tracks[tid]['hits'] += 1
            self.tracks[tid]['age'] = 0
            assigned_results.append((tid, detections[di]))

        matched_d_set = set(matched_d)
        for di, det in enumerate(detections):
            if di not in matched_d_set:
                tid = self._create_track(det)
                assigned_results.append((tid, det))

        matched_t_set = set(matched_t)
        for i, tid in enumerate(track_ids):
            if i not in matched_t_set:
                self.tracks[tid]['age'] += 1

        self.tracks = {tid: t for tid, t in self.tracks.items() if t['age'] <= self.max_age}
        return assigned_results

    def _create_track(self, det: Detection):
        track_id = self.next_id
        self.tracks[track_id] = {'id': track_id, 'last_det': det, 'hits': 1, 'age': 0}
        self.next_id += 1
        return track_id

    @staticmethod
    def _iou(a, b):
        xi1, yi1 = max(a[0], b[0]), max(a[1], b[1])
        xi2, yi2 = min(a[2], b[2]), min(a[3], b[3])
        inter = max(0, xi2-xi1) * max(0, yi2-yi1)
        ua = (a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - inter
        return inter / ua if ua > 0 else 0

    @staticmethod
    def _hungarian_match(iou_matrix, thresh=0.2):
        matched_t, matched_d = [], []
        used_t, used_d = set(), set()
        flat_sorted = sorted(np.ndindex(iou_matrix.shape), key=lambda x: -iou_matrix[x])
        for (ti, di) in flat_sorted:
            if iou_matrix[ti, di] < thresh:
                break
            if ti not in used_t and di not in used_d:
                matched_t.append(ti)
                matched_d.append(di)
                used_t.add(ti)
                used_d.add(di)
        return matched_t, matched_d

# ─────────────────────────────────────────────────────
# 6. LLM Client (OpenAI-compatible / Anthropic)
# ─────────────────────────────────────────────────────
class LLMClient:
    def __init__(self):
        self.openai_api_key = Config.MLLM_API_KEY
        self.openai_base_url = Config.MLLM_BASE_URL.rstrip('/')
        self.openai_model = Config.MLLM_MODEL or 'kimi-k2.5'
        self.anthropic_api_key = Config.ANTHROPIC_API_KEY
        self.anthropic_model = Config.LLM_MODEL
        self.timeout_sec = max(10, Config.MLLM_TIMEOUT_SEC)
        self.provider = self._select_provider()
        self.available = self.provider is not None
        self._call_count = 0
        self._call_lock = threading.Lock()

        if self.available:
            logger.info(f"LLM enabled via provider: {self.provider}, timeout={self.timeout_sec}s")
        else:
            logger.warning("No LLM provider configured.")

    def _select_provider(self) -> Optional[str]:
        if self.openai_api_key and self.openai_base_url:
            return 'openai_compatible'
        if self.anthropic_api_key and self.anthropic_api_key != 'your_api_key_here':
            return 'anthropic'
        return None

    def _is_openai_compatible(self) -> bool:
        return self.provider == 'openai_compatible'

    def _encode_image(self, img_path_or_arr, max_size=512) -> Optional[Tuple[str, str]]:
        """Returns (base64_data, media_type) or None. Resizes large images."""
        try:
            if isinstance(img_path_or_arr, np.ndarray):
                img = img_path_or_arr
                h, w = img.shape[:2]
                if max(h, w) > max_size:
                    scale = max_size / max(h, w)
                    img = cv2.resize(img, (int(w*scale), int(h*scale)))
                ok, buf = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 85])
                if not ok:
                    return None
                return base64.b64encode(buf.tobytes()).decode('utf-8'), 'image/jpeg'

            if isinstance(img_path_or_arr, str) and os.path.exists(img_path_or_arr):
                img = cv2.imread(img_path_or_arr)
                if img is None:
                    return None
                h, w = img.shape[:2]
                if max(h, w) > max_size:
                    scale = max_size / max(h, w)
                    img = cv2.resize(img, (int(w*scale), int(h*scale)))
                ok, buf = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 85])
                if not ok:
                    return None
                return base64.b64encode(buf.tobytes()).decode('utf-8'), 'image/jpeg'
        except Exception as e:
            logger.debug(f"Image encode error: {e}")
        return None

    def _make_image_part(self, b64_data: str, media_type: str) -> dict:
        if self._is_openai_compatible():
            return {
                'type': 'image_url',
                'image_url': {'url': f'data:{media_type};base64,{b64_data}'},
            }
        return {
            'type': 'image',
            'source': {'type': 'base64', 'media_type': media_type, 'data': b64_data},
        }

    def _call_api(self, messages: list, system: str = '') -> Optional[str]:
        if not self.available:
            return None

        for attempt in range(Config.LLM_RETRY_COUNT):
            try:
                if self._is_openai_compatible():
                    result = self._call_openai_compatible(messages, system)
                else:
                    result = self._call_anthropic(messages, system)
                if result is not None:
                    with self._call_lock:
                        self._call_count += 1
                    return result
            except Exception as e:
                logger.warning(f"LLM API attempt {attempt+1}/{Config.LLM_RETRY_COUNT} failed: {e}")

            if attempt < Config.LLM_RETRY_COUNT - 1:
                time.sleep(Config.LLM_RETRY_DELAY * (attempt + 1))

        return None

    def _call_openai_compatible(self, messages: list, system: str = '') -> Optional[str]:
        payload_messages = list(messages)
        if system:
            payload_messages = [{'role': 'system', 'content': system}] + payload_messages
        body = {
            'model': self.openai_model,
            'messages': payload_messages,
            'temperature': 1,
            'max_tokens': Config.LLM_MAX_TOKENS,
        }
        req = urllib.request.Request(
            f'{self.openai_base_url}/chat/completions',
            data=json.dumps(body).encode('utf-8'),
            headers={
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {self.openai_api_key}',
            },
            method='POST',
        )
        with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
            result = json.loads(resp.read())
            msg = result.get('choices', [{}])[0].get('message', {})
            content = msg.get('content')
            reasoning = msg.get('reasoning_content', '')

            # kimi-k2.5 often puts the JSON in content but reasoning in reasoning_content.
            # If content is empty or has no JSON, try to extract from reasoning_content too.
            texts_to_try = []
            if isinstance(content, str) and content.strip():
                texts_to_try.append(content)
            if isinstance(content, list):
                parts = [part.get('text', '') for part in content if isinstance(part, dict)]
                joined = '\n'.join(p for p in parts if p)
                if joined.strip():
                    texts_to_try.append(joined)
            if isinstance(reasoning, str) and reasoning.strip():
                texts_to_try.append(reasoning)

            # Return first text that exists; JSON extraction will happen later
            # Combine all available text so JSON can be found anywhere
            combined = '\n'.join(texts_to_try)
            if combined.strip():
                return combined
        return None

    def _call_anthropic(self, messages: list, system: str = '') -> Optional[str]:
        body = {
            'model': self.anthropic_model,
            'max_tokens': Config.LLM_MAX_TOKENS,
            'messages': messages,
        }
        if system:
            body['system'] = system
        req = urllib.request.Request(
            'https://api.anthropic.com/v1/messages',
            data=json.dumps(body).encode('utf-8'),
            headers={
                'Content-Type': 'application/json',
                'x-api-key': self.anthropic_api_key,
                'anthropic-version': '2023-06-01',
            },
            method='POST',
        )
        with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
            result = json.loads(resp.read())
            return result['content'][0]['text']

    @staticmethod
    def _extract_json_payload(text: Optional[str]) -> Optional[dict]:
        if not text:
            return None

        # Strategy 1: Try full text as JSON
        candidates = [text.strip()]

        # Strategy 2: Extract from code blocks
        candidates.extend(
            block.strip()
            for block in re.findall(r'```(?:json)?\s*(.*?)```', text, flags=re.DOTALL | re.IGNORECASE)
            if block.strip()
        )

        for candidate in candidates:
            try:
                obj = json.loads(candidate)
                if isinstance(obj, dict):
                    return obj
            except Exception:
                pass

        # Strategy 3: Find JSON object boundaries (handle multiple {})
        for m in re.finditer(r'\{[^{}]*"person_id"[^{}]*\}', text):
            try:
                obj = json.loads(m.group())
                if isinstance(obj, dict):
                    return obj
            except Exception:
                pass

        # Strategy 4: Generic first-to-last brace
        start = text.find('{')
        end = text.rfind('}')
        if start != -1 and end > start:
            snippet = text[start:end + 1]
            try:
                obj = json.loads(snippet)
                if isinstance(obj, dict):
                    return obj
            except Exception:
                pass

        # Strategy 5: Regex fallback — extract person_id and confidence from
        # reasoning text when model outputs Chinese analysis instead of JSON.
        # Handles patterns like: person_001, confidence 0.85
        pid_match = re.search(r'(person_\d+)', text)
        conf_match = re.search(r'(?:confidence|置信度|可能性|概率)[^\d]*(\d+\.?\d*)', text, re.IGNORECASE)
        if pid_match:
            conf = 0.5  # default moderate confidence
            if conf_match:
                c = float(conf_match.group(1))
                conf = c if c <= 1.0 else c / 100.0
            return {
                'person_id': pid_match.group(1),
                'confidence': conf,
                'reason': ['extracted_from_reasoning']
            }

        return None

    @staticmethod
    def _to_confidence(value: Any) -> float:
        try:
            num = float(value)
        except Exception:
            return 0.0
        return max(0.0, min(1.0, num))

    @staticmethod
    def _ensure_reason_list(value: Any) -> List[str]:
        if isinstance(value, list):
            return [str(v) for v in value if str(v).strip()]
        if isinstance(value, str) and value.strip():
            return [value.strip()]
        return []

    def match_track_to_person(self, track_images: List[np.ndarray],
                               person_library: 'PersonLibrary',
                               emb_suggestion: str = '',
                               emb_score: float = 0.0) -> dict:
        """Use LLM to identify which person appears in the track images."""
        if not self.available or not person_library.persons:
            return {'person_id': 'unknown', 'confidence': 0.0, 'reason': ['LLM unavailable']}

        person_ids = person_library.all_person_ids()
        person_info = []
        for pid in person_ids:
            name = person_library.get_person_name(pid)
            person_info.append(f"{pid} ({name})")

        system_prompt = (
            "你是一位专业的影视人物识别专家。你需要根据提供的视频帧截图和人物库参考图片，"
            "准确判断视频帧中出现的是哪个人物。\n\n"
            "注意事项：\n"
            "1. 仔细比对面部特征（五官轮廓、脸型、发型等）\n"
            "2. 考虑拍摄角度、光线、表情变化等因素\n"
            "3. 如果无法确定，请返回unknown\n"
            "4. 同一个人在不同角度/光线下可能看起来不同，但核心面部特征应该一致\n"
            "5. 不要仅凭服装颜色判断，要重点看面部\n"
            "6. 必须严格返回JSON格式"
        )

        content = []
        content.append({'type': 'text', 'text': '## 待识别的视频帧人物截图（来自同一个跟踪轨迹）：'})
        img_count = 0
        for img in track_images[:4]:
            enc = self._encode_image(img)
            if enc:
                b64, mt = enc
                content.append(self._make_image_part(b64, mt))
                img_count += 1

        if img_count == 0:
            return {'person_id': 'unknown', 'confidence': 0.0, 'reason': ['No valid images']}

        content.append({'type': 'text', 'text': '\n## 人物库参考图片：'})
        for pid in person_ids:
            name = person_library.get_person_name(pid)
            content.append({'type': 'text', 'text': f'\n### {pid} ({name}):'})
            for ref_path in person_library.get_ref_images(pid)[:2]:
                enc = self._encode_image(ref_path, max_size=384)
                if enc:
                    b64, mt = enc
                    content.append(self._make_image_part(b64, mt))

        hint = ''
        if emb_suggestion and emb_suggestion != 'unknown' and emb_score > 0.3:
            hint = f"\n（嵌入特征匹配建议：{emb_suggestion}，相似度={emb_score:.3f}，仅供参考，请以视觉判断为准）"

        content.append({
            'type': 'text',
            'text': (
                f"\n## 可选人物：{', '.join(person_info)}, unknown{hint}\n\n"
                "请仔细比对上方视频帧截图中的人物与每个参考人物的面部特征，给出你的判断。\n"
                "严格返回以下JSON格式（不要包含其他文字）：\n"
                '{"person_id":"person_xxx或unknown","confidence":0.0到1.0,"reason":["判断依据1","判断依据2"]}'
            )
        })

        response = self._call_api([{'role': 'user', 'content': content}], system_prompt)
        parsed = self._extract_json_payload(response)
        if not parsed:
            logger.warning(f"LLM response parse failed: {response[:200] if response else 'None'}")
            return {'person_id': 'unknown', 'confidence': 0.0, 'reason': ['Parse error']}

        person_id = str(parsed.get('person_id', 'unknown')).strip()
        if person_id not in person_ids:
            person_id = 'unknown'
        return {
            'person_id': person_id,
            'confidence': self._to_confidence(parsed.get('confidence', 0.0)),
            'reason': self._ensure_reason_list(parsed.get('reason')),
        }

    def get_call_count(self) -> int:
        with self._call_lock:
            return self._call_count


# ─────────────────────────────────────────────────────
# 7. Output Manager
# ─────────────────────────────────────────────────────
class OutputManager:
    def __init__(self, output_dir: str):
        self.output_dir = Path(output_dir)
        self.frames_dir = self.output_dir / 'frames'
        self.tracks_dir = self.output_dir / 'tracks'
        self.results_dir = self.output_dir / 'results'
        for d in [self.frames_dir, self.tracks_dir, self.results_dir]:
            d.mkdir(parents=True, exist_ok=True)

    def save_frame_sample(self, frame_idx: int, frame: np.ndarray,
                          detections: List[Detection], fps: float):
        annotated = frame.copy()
        for det in detections:
            x1, y1, x2, y2 = det.bbox
            cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 255, 0), 2)
            cv2.putText(annotated, f'f{frame_idx}', (x1, y1-5),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0,255,0), 1)
        cv2.imwrite(str(self.frames_dir / f'frame_{frame_idx:06d}.jpg'), annotated)

    def save_track_samples(self, tracks: Dict[int, Track]):
        for tid, track in tracks.items():
            track_dir = self.tracks_dir / f'track_{tid:04d}'
            track_dir.mkdir(exist_ok=True)
            meta = {
                'track_id': tid,
                'person_id': track.person_id,
                'confidence': track.assign_confidence,
                'method': track.assign_method,
                'frame_count': len(track.detections),
                'frame_range': [
                    track.detections[0].frame_idx if track.detections else -1,
                    track.detections[-1].frame_idx if track.detections else -1
                ]
            }
            with open(track_dir / 'meta.json', 'w', encoding='utf-8') as f:
                json.dump(meta, f, ensure_ascii=False, indent=2)
            dets = track.detections
            indices = np.linspace(0, len(dets)-1, min(8, len(dets)), dtype=int)
            for i, idx in enumerate(indices):
                det = dets[int(idx)]
                if det.face_crop is not None:
                    cv2.imwrite(str(track_dir / f'face_{i:02d}_f{det.frame_idx:06d}.jpg'), det.face_crop)
                if det.body_crop is not None:
                    cv2.imwrite(str(track_dir / f'body_{i:02d}_f{det.frame_idx:06d}.jpg'), det.body_crop)

    def save_results(self, frame_results: list, person_segments: dict, stats: dict):
        with open(self.results_dir / 'frame_results.json', 'w', encoding='utf-8') as f:
            json.dump(frame_results, f, ensure_ascii=False, indent=2)
        with open(self.results_dir / 'person_segments.json', 'w', encoding='utf-8') as f:
            json.dump(person_segments, f, ensure_ascii=False, indent=2)
        with open(self.results_dir / 'statistics.json', 'w', encoding='utf-8') as f:
            json.dump(stats, f, ensure_ascii=False, indent=2)

        person_index: Dict[str, List[dict]] = defaultdict(list)
        for frame_result in frame_results:
            frame_idx = frame_result.get('frame_idx')
            ts_ms = frame_result.get('timestamp_ms')
            seen = set()
            for person_item in frame_result.get('persons', []):
                person_id = person_item.get('person_id')
                if not person_id or person_id == 'unknown' or person_id in seen:
                    continue
                seen.add(person_id)
                person_index[person_id].append({
                    'frame_idx': int(frame_idx),
                    'timestamp_ms': int(ts_ms)
                })
        with open(self.results_dir / 'person_frame_index.json', 'w', encoding='utf-8') as f:
            json.dump(person_index, f, ensure_ascii=False, indent=2)

        logger.info(f"Results saved to: {self.results_dir}")

# ─────────────────────────────────────────────────────
# 8. Main Pipeline
# ─────────────────────────────────────────────────────
class VideoPipeline:
    def __init__(self, video_path: str, library_dir: str, output_dir: str):
        self.video_path = video_path
        self.output_dir = output_dir
        self.fps = 0.0
        self.total_frames = 0
        self.duration_ms = 0

        logger.info("Initializing pipeline components...")
        self.face_detector = FaceDetector()
        self.person_detector = PersonDetector()
        self.extractor = EmbeddingExtractor()
        self.library = PersonLibrary(library_dir, self.extractor, self.face_detector)
        self.tracker = MOTTracker(
            iou_thresh=Config.IOU_THRESHOLD,
            max_age=Config.MAX_AGE,
            min_hits=Config.MIN_HITS
        )
        self.llm = LLMClient()
        self.output = OutputManager(output_dir)

        # State
        self.tracks: Dict[int, Track] = {}
        self.frame_results = []
        self._llm_lock = threading.Lock()

    def run(self):
        logger.info(f"Starting pipeline for: {self.video_path}")
        start_time = time.time()

        # Step 1: Open video
        cap = cv2.VideoCapture(self.video_path)
        if not cap.isOpened():
            raise RuntimeError(f"Cannot open video: {self.video_path}")

        fps = cap.get(cv2.CAP_PROP_FPS)
        if fps <= 0:
            logger.warning("Invalid FPS, fallback to 25.0")
            fps = 25.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        duration_ms = int(total_frames / fps * 1000)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self.fps = fps
        self.total_frames = total_frames
        self.duration_ms = duration_ms

        logger.info(f"Video info: {width}x{height}, {fps:.2f}fps, {total_frames} frames, {duration_ms/1000:.1f}s")

        # Step 2-5: Frame extraction + Detection + MOT
        interval = Config.FRAME_SAMPLE_INTERVAL
        frame_idx = 0
        processed = 0

        logger.info(f"Processing frames (every {interval} frames)...")

        while True:
            ret, frame = cap.read()
            if not ret:
                break

            if frame_idx % interval == 0:
                timestamp_ms = int(frame_idx / fps * 1000)
                detections = self._process_frame(frame, frame_idx, timestamp_ms)

                track_assignments = self.tracker.update(detections)
                for tid, det in track_assignments:
                    if tid not in self.tracks:
                        self.tracks[tid] = Track(track_id=tid)
                    self.tracks[tid].detections.append(det)

                if processed % 25 == 0 and detections:
                    self.output.save_frame_sample(frame_idx, frame, detections, fps)

                processed += 1
                if processed % 100 == 0:
                    elapsed = time.time() - start_time
                    eta = elapsed / processed * (total_frames / interval - processed)
                    logger.info(f"Progress: {frame_idx}/{total_frames} frames | "
                               f"Tracks: {len(self.tracks)} | ETA: {eta:.0f}s")

            frame_idx += 1

        cap.release()
        logger.info(f"Frame processing complete. Total tracks: {len(self.tracks)}")

        # Step 5.5: Split mixed-person tracks by embedding consistency
        logger.info("Splitting mixed-person tracks...")
        self._split_mixed_tracks()

        # Step 5.6: Merge fragmented tracks (same person)
        logger.info("Merging fragmented tracks...")
        self._merge_fragmented_tracks()

        # Step 6: Track-to-Person matching — ALL tracks go through LLM
        logger.info("Matching tracks to persons (embedding + LLM for ALL tracks)...")
        self._match_all_tracks()

        # Save track samples
        logger.info("Saving track samples...")
        self.output.save_track_samples(self.tracks)

        # Step 8: Build frame results
        logger.info("Building frame-level results...")
        frame_results = self._build_frame_results(fps, total_frames)

        # Step 9: Merge appearance segments
        logger.info("Merging appearance segments...")
        person_segments = self._merge_segments(frame_results, fps)

        # Statistics
        stats = self._compute_stats(
            person_segments=person_segments,
            total_duration_ms=duration_ms,
            fps=fps,
            frame_results=frame_results,
            total_frames=total_frames
        )

        # Save all results
        self.output.save_results(frame_results, person_segments, stats)

        elapsed = time.time() - start_time
        logger.info(f"Pipeline complete in {elapsed:.1f}s | LLM calls: {self.llm.get_call_count()}")
        logger.info(f"Output directory: {self.output_dir}")

        return person_segments, frame_results, stats

    @staticmethod
    def _boxes_overlap(a: List[int], b: List[int], thresh: float = 0.4) -> bool:
        """Check if box b is significantly covered by box a (b is inside a)."""
        xi1, yi1 = max(a[0], b[0]), max(a[1], b[1])
        xi2, yi2 = min(a[2], b[2]), min(a[3], b[3])
        inter = max(0, xi2 - xi1) * max(0, yi2 - yi1)
        area_b = max(1, (b[2] - b[0]) * (b[3] - b[1]))
        return inter / area_b > thresh

    def _process_frame(self, frame: np.ndarray, frame_idx: int, timestamp_ms: int) -> List[Detection]:
        """Detect faces AND bodies in parallel, merge and deduplicate.

        Strategy:
        - Always run face detection (YuNet/Haar) → high-quality detections with SFace embedding
        - Always run body detection (HOG) → catches back-of-head, side views, occluded persons
        - Deduplicate: if a body box heavily overlaps a face-derived box, skip it
        - This ensures multi-person scenes are fully captured even when some faces are hidden
        """
        detections = []
        h, w = frame.shape[:2]

        # === Phase 1: Face detection (always) ===
        face_bboxes, raw_faces = self.face_detector.detect(frame)
        face_derived_boxes = []  # track the full body boxes derived from faces, for dedup

        for i, bbox in enumerate(face_bboxes):
            x1, y1, x2, y2 = bbox
            # Face crop with padding
            pad = int((y2 - y1) * 0.3)
            fx1, fy1 = max(0, x1 - pad), max(0, y1 - pad)
            fx2, fy2 = min(w, x2 + pad), min(h, y2 + pad)
            face_crop = frame[fy1:fy2, fx1:fx2]

            # Body crop: extend face bbox to approximate full body
            bw = x2 - x1
            bh = y2 - y1
            bx1, by1 = max(0, x1 - bw), max(0, y1 - int(bh * 0.3))
            bx2, by2 = min(w, x2 + bw), min(h, y2 + int(bh * 4))
            body_crop = frame[by1:by2, bx1:bx2]
            face_derived_boxes.append([bx1, by1, bx2, by2])

            # Embedding: prefer SFace, fallback to traditional
            emb = None
            if raw_faces is not None and i < len(raw_faces) and self.extractor.sface is not None:
                emb = self.extractor.extract_sface(frame, raw_faces[i])
            if emb is None:
                emb = self.extractor.extract(face_crop)

            det = Detection(
                frame_idx=frame_idx,
                timestamp_ms=timestamp_ms,
                bbox=bbox,
                confidence=float(raw_faces[i][14]) if raw_faces is not None and i < len(raw_faces) else 0.8,
                face_crop=face_crop if face_crop.size > 0 else None,
                body_crop=body_crop if body_crop.size > 0 else None,
                embedding=emb
            )
            detections.append(det)

        # === Phase 2: Body detection (always, in parallel) ===
        body_bboxes = self.person_detector.detect(frame)

        for bbox in body_bboxes:
            bx1, by1, bx2, by2 = bbox

            # Deduplicate: skip if this body box heavily overlaps any face-derived body box
            already_covered = False
            for fb in face_derived_boxes:
                if self._boxes_overlap(fb, bbox, thresh=0.4):
                    already_covered = True
                    break
            if already_covered:
                continue

            # This is an extra person not captured by face detection (back, side, occluded)
            body_crop = frame[by1:by2, bx1:bx2]
            if body_crop.size == 0:
                continue

            # Try to find a face within this body region for better embedding
            body_region = frame[by1:by2, bx1:bx2]
            face_crop_in_body = None
            emb = None

            # Try face detection within the body crop (might catch small/angled faces)
            sub_face_bboxes, sub_raw_faces = self.face_detector.detect(body_region)
            if sub_face_bboxes:
                sfx1, sfy1, sfx2, sfy2 = sub_face_bboxes[0]
                face_crop_in_body = body_region[sfy1:sfy2, sfx1:sfx2]
                if sub_raw_faces is not None and self.extractor.sface is not None:
                    # Adjust raw_faces coordinates to full frame for SFace
                    adjusted_face = sub_raw_faces[0].copy()
                    adjusted_face[0] += bx1  # x offset
                    adjusted_face[1] += by1  # y offset
                    emb = self.extractor.extract_sface(frame, adjusted_face)
                if emb is None and face_crop_in_body is not None and face_crop_in_body.size > 0:
                    emb = self.extractor.extract(face_crop_in_body)

            if emb is None:
                emb = self.extractor.extract(body_crop)

            det = Detection(
                frame_idx=frame_idx,
                timestamp_ms=timestamp_ms,
                bbox=bbox,
                confidence=0.5,
                face_crop=face_crop_in_body if face_crop_in_body is not None and face_crop_in_body.size > 0 else None,
                body_crop=body_crop,
                embedding=emb
            )
            detections.append(det)

        return detections

    def _split_mixed_tracks(self):
        """Split tracks that contain multiple persons by detecting embedding changes.

        Uses pairwise comparison between consecutive detections' embeddings.
        When similarity drops below threshold, the track is split at that point.
        This handles shot/reverse-shot dialogues where the tracker links different
        faces occupying the same screen position across cuts.
        """
        if not self.tracks:
            return

        SPLIT_THRESH = 0.50       # cosine sim below this between consecutive dets => split
        MIN_TRACK_LEN = 6        # don't split tiny tracks
        MAX_TRACK_ID = max(self.tracks.keys())
        next_id = MAX_TRACK_ID + 1
        new_tracks: Dict[int, Track] = {}
        total_splits = 0

        for tid, track in list(self.tracks.items()):
            dets = sorted(track.detections, key=lambda d: d.frame_idx)
            if len(dets) < MIN_TRACK_LEN:
                continue

            # Gather embeddings, filter to one consistent dimension
            all_with_emb = [(i, d) for i, d in enumerate(dets)
                            if d.embedding is not None]
            if len(all_with_emb) < MIN_TRACK_LEN:
                continue

            dim_counts: Dict[int, int] = defaultdict(int)
            for _, d in all_with_emb:
                dim_counts[d.embedding.shape[0]] += 1
            preferred_dim = 128 if dim_counts.get(128, 0) >= MIN_TRACK_LEN else \
                            max(dim_counts.keys(), key=lambda k: dim_counts[k])
            filtered = [(i, d) for i, d in all_with_emb
                        if d.embedding.shape[0] == preferred_dim]
            if len(filtered) < MIN_TRACK_LEN:
                continue

            # Normalize all embeddings
            emb_list = []
            idx_list = []
            for det_idx, d in filtered:
                e = d.embedding.copy()
                norm = np.linalg.norm(e)
                if norm > 0:
                    e = e / norm
                emb_list.append(e)
                idx_list.append(det_idx)

            # Cluster-anchor approach: maintain running average for current segment.
            # Compare each new embedding against the segment anchor. When similarity
            # drops below threshold AND confirmed by lookback window, split.
            # This avoids false splits from frame-to-frame noise.
            split_det_indices = []
            anchor = emb_list[0].copy()
            anchor_count = 1
            for j in range(1, len(emb_list)):
                sim = float(np.dot(anchor, emb_list[j]))
                if sim < SPLIT_THRESH:
                    # Confirm with lookback: average of last few embeddings vs current
                    lookback = emb_list[max(0, j - 3):j]
                    avg_recent = np.mean(np.stack(lookback), axis=0)
                    norm_r = np.linalg.norm(avg_recent)
                    if norm_r > 0:
                        avg_recent = avg_recent / norm_r
                    sim_recent = float(np.dot(avg_recent, emb_list[j]))
                    if sim_recent < SPLIT_THRESH:
                        split_det_indices.append(idx_list[j])
                        anchor = emb_list[j].copy()
                        anchor_count = 1
                        continue
                # Update anchor with exponential moving average (capped)
                anchor = (anchor * anchor_count + emb_list[j]) / (anchor_count + 1)
                norm_a = np.linalg.norm(anchor)
                if norm_a > 0:
                    anchor = anchor / norm_a
                anchor_count = min(anchor_count + 1, 10)

            if not split_det_indices:
                continue

            # Build segments
            split_det_indices = sorted(set(split_det_indices))
            segments: List[List[Detection]] = []
            prev = 0
            for split_idx in split_det_indices:
                seg = dets[prev:split_idx]
                if seg:
                    segments.append(seg)
                prev = split_idx
            last_seg = dets[prev:]
            if last_seg:
                segments.append(last_seg)

            # Merge back tiny segments (<3 dets) into their nearest neighbor by similarity
            if len(segments) > 1:
                merged_segs: List[List[Detection]] = [segments[0]]
                for seg in segments[1:]:
                    if len(seg) < 3 and merged_segs:
                        # Merge into previous segment
                        merged_segs[-1].extend(seg)
                    else:
                        merged_segs.append(seg)
                segments = merged_segs

            if len(segments) <= 1:
                continue

            # Replace original track with first segment, create new tracks for rest
            logger.info(f"Splitting Track {tid} ({len(dets)} dets) into {len(segments)} segments: "
                        f"{[len(s) for s in segments]}")
            track.detections = segments[0]
            for seg in segments[1:]:
                new_track = Track(track_id=next_id, detections=seg)
                new_tracks[next_id] = new_track
                next_id += 1
                total_splits += 1

        # Add new tracks
        self.tracks.update(new_tracks)

        if total_splits:
            logger.info(f"Track splitting: created {total_splits} new sub-tracks, "
                        f"total tracks now: {len(self.tracks)}")

    def _merge_fragmented_tracks(self):
        """Merge short tracks that belong to the same person based on embedding similarity."""
        if not self.tracks:
            return

        track_embs: Dict[int, np.ndarray] = {}
        for tid, track in self.tracks.items():
            embs = [d.embedding for d in track.detections if d.embedding is not None]
            if not embs:
                continue
            # Group by dimension to avoid inhomogeneous arrays
            by_dim: Dict[int, list] = defaultdict(list)
            for e in embs:
                by_dim[e.shape[0]].append(e)
            # Prefer SFace (128-d), then largest group
            preferred_dim = 128 if 128 in by_dim else max(by_dim.keys(), key=lambda d: len(by_dim[d]))
            same_dim = by_dim[preferred_dim]
            avg = np.mean(np.stack(same_dim), axis=0)
            norm = np.linalg.norm(avg)
            track_embs[tid] = avg / norm if norm > 0 else avg

        sorted_tids = sorted(self.tracks.keys(),
                             key=lambda t: self.tracks[t].detections[0].frame_idx if self.tracks[t].detections else 0)

        merged_into: Dict[int, int] = {}

        for i, tid_a in enumerate(sorted_tids):
            if tid_a in merged_into or tid_a not in track_embs:
                continue
            track_a = self.tracks[tid_a]
            if not track_a.detections:
                continue
            end_frame_a = track_a.detections[-1].frame_idx

            for tid_b in sorted_tids[i + 1:]:
                if tid_b in merged_into or tid_b not in track_embs:
                    continue
                # Only merge if embeddings are same type (same dimension)
                if track_embs[tid_a].shape != track_embs[tid_b].shape:
                    continue
                track_b = self.tracks[tid_b]
                if not track_b.detections:
                    continue
                start_frame_b = track_b.detections[0].frame_idx

                gap = start_frame_b - end_frame_a
                if gap < -Config.FRAME_SAMPLE_INTERVAL * 2:
                    continue
                if gap > Config.MAX_AGE * Config.FRAME_SAMPLE_INTERVAL:
                    continue

                sim = float(np.dot(track_embs[tid_a], track_embs[tid_b]))
                if sim >= Config.TRACK_MERGE_THRESH:
                    track_a.detections.extend(track_b.detections)
                    track_a.detections.sort(key=lambda d: d.frame_idx)
                    merged_into[tid_b] = tid_a
                    embs = [d.embedding for d in track_a.detections if d.embedding is not None]
                    if embs:
                        target_dim = track_embs[tid_a].shape[0]
                        same_dim = [e for e in embs if e.shape[0] == target_dim]
                        if same_dim:
                            avg = np.mean(np.stack(same_dim), axis=0)
                            norm = np.linalg.norm(avg)
                            track_embs[tid_a] = avg / norm if norm > 0 else avg
                    end_frame_a = track_a.detections[-1].frame_idx

        for tid in merged_into:
            del self.tracks[tid]

        if merged_into:
            logger.info(f"Track merging: {len(merged_into)} tracks merged, {len(self.tracks)} remaining")

    def _compute_track_embedding(self, track: Track) -> Tuple[Optional[np.ndarray], bool]:
        """Compute average embedding for a track. Returns (embedding, is_sface)."""
        dets = track.detections
        embeddings = [d.embedding for d in dets if d.embedding is not None]
        if not embeddings:
            return None, False
        by_dim: Dict[int, list] = defaultdict(list)
        for e in embeddings:
            by_dim[e.shape[0]].append(e)
        use_sface = 128 in by_dim
        preferred_dim = 128 if use_sface else max(by_dim.keys(), key=lambda d: len(by_dim[d]))
        same_dim = by_dim[preferred_dim]
        avg_emb = np.mean(np.stack(same_dim), axis=0)
        norm = np.linalg.norm(avg_emb)
        if norm > 0:
            avg_emb = avg_emb / norm
        return avg_emb, use_sface

    def _match_all_tracks(self):
        """Two-pass matching with parallel LLM calls + auto gallery expansion.

        Speed optimizations vs v10:
        - Parallel LLM calls (8 concurrent) instead of sequential
        - Short tracks (≤2 dets) with decent embedding skip LLM
        - SFace high-confidence threshold lowered to skip more LLM calls
        - Pass 1 splits into: embedding-only batch → parallel LLM batch
        """
        if not self.tracks:
            return

        LLM_CONCURRENCY = 8  # parallel LLM calls

        # Sort tracks by importance (longer tracks first)
        sorted_tracks = sorted(
            self.tracks.items(),
            key=lambda x: len(x[1].detections),
            reverse=True
        )

        # ═══════════ PHASE 1: Embedding pre-match (instant, no API) ═══════════
        logger.info("=== PHASE 1: Embedding pre-matching ===")
        emb_resolved = 0
        needs_llm: List[Tuple[int, Track, str, float, list]] = []  # (tid, track, emb_pid, emb_conf, images)
        pass1_unknown_tids = []

        for tid, track in sorted_tracks:
            dets = track.detections
            if not dets:
                track.person_id = 'unknown'
                track.assign_method = 'no_detections'
                continue

            # Embedding matching
            avg_emb, use_sface = self._compute_track_embedding(track)
            if avg_emb is not None:
                emb_pid, emb_conf = self.library.match_embedding(avg_emb, use_sface=use_sface)
            else:
                emb_pid, emb_conf = 'unknown', 0.0

            # Collect images for LLM
            face_crops = [d.face_crop for d in dets if d.face_crop is not None]
            body_crops = [d.body_crop for d in dets if d.body_crop is not None]
            query_images = face_crops if face_crops else body_crops

            # FAST PATH 1: No images available — use embedding only
            if not query_images:
                track.person_id = emb_pid if emb_pid != 'unknown' else 'unknown'
                track.assign_confidence = emb_conf
                track.assign_method = 'embedding_only'
                emb_resolved += 1
                if track.person_id == 'unknown':
                    pass1_unknown_tids.append(tid)
                continue

            # FAST PATH 2: Short track (≤3 dets) + good SFace confidence → skip LLM
            if emb_conf >= 0.45 and emb_pid != 'unknown' and len(dets) <= 3:
                has_sface = any(d.embedding is not None and d.embedding.shape[0] == 128
                               for d in dets if d.embedding is not None)
                if has_sface:
                    track.person_id = emb_pid
                    track.assign_confidence = emb_conf
                    track.assign_method = 'sface_short'
                    emb_resolved += 1
                    continue

            # FAST PATH 3: High SFace confidence → skip LLM
            if emb_conf >= 0.60 and emb_pid != 'unknown':
                has_sface = any(d.embedding is not None and d.embedding.shape[0] == 128
                               for d in dets if d.embedding is not None)
                if has_sface:
                    track.person_id = emb_pid
                    track.assign_confidence = emb_conf
                    track.assign_method = 'sface_high'
                    emb_resolved += 1
                    continue

            # Sample diverse images
            if len(query_images) > 4:
                indices = np.linspace(0, len(query_images) - 1, 4, dtype=int)
                query_images = [query_images[i] for i in indices]

            needs_llm.append((tid, track, emb_pid, emb_conf, query_images))

        logger.info(f"Phase 1 done: {emb_resolved} resolved by embedding, "
                    f"{len(needs_llm)} need LLM verification")

        # ═══════════ PHASE 2: Parallel LLM verification ═══════════
        logger.info(f"=== PHASE 2: Parallel LLM verification ({len(needs_llm)} tracks, {LLM_CONCURRENCY} concurrent) ===")
        gallery_expanded = 0
        import threading
        gallery_lock = threading.Lock()

        def _llm_match_one(item):
            nonlocal gallery_expanded
            tid, track, emb_pid, emb_conf, query_images = item
            dets = track.detections

            try:
                result = self.llm.match_track_to_person(
                    query_images, self.library,
                    emb_suggestion=emb_pid, emb_score=emb_conf
                )
                llm_pid = result.get('person_id', 'unknown')
                llm_conf = result.get('confidence', 0.0)
            except Exception as e:
                logger.warning(f"Track {tid} LLM error: {e}")
                llm_pid, llm_conf = 'unknown', 0.0

            # Decision logic
            if llm_pid != 'unknown' and llm_conf >= 0.5:
                track.person_id = llm_pid
                track.assign_confidence = llm_conf
                track.assign_method = 'llm_verified'
            elif llm_pid != 'unknown' and llm_conf >= 0.3 and llm_pid == emb_pid:
                track.person_id = llm_pid
                track.assign_confidence = max(llm_conf, emb_conf)
                track.assign_method = 'llm_emb_agree'
            elif emb_pid != 'unknown' and emb_conf >= Config.EMB_HIGH_CONF:
                track.person_id = emb_pid
                track.assign_confidence = emb_conf
                track.assign_method = 'embedding_fallback'
            else:
                track.person_id = llm_pid if llm_pid != 'unknown' else emb_pid
                track.assign_confidence = max(llm_conf, emb_conf)
                track.assign_method = 'best_guess'

            logger.info(f"Track {tid} ({len(dets)} dets): "
                        f"emb={emb_pid}({emb_conf:.3f}) -> LLM={llm_pid}({llm_conf:.3f}) "
                        f"-> final={track.person_id} [{track.assign_method}]")

            # Gallery expansion (thread-safe)
            if (track.person_id != 'unknown' and track.assign_confidence >= 0.75
                    and track.assign_method in ('llm_verified', 'llm_emb_agree')):
                for d in dets:
                    if d.face_crop is not None and d.embedding is not None:
                        sface_emb = d.embedding if d.embedding.shape[0] == 128 else None
                        trad_emb = d.embedding if d.embedding.shape[0] != 128 else None
                        with gallery_lock:
                            self.library.expand_gallery(
                                track.person_id, d.face_crop, sface_emb, trad_emb
                            )
                            gallery_expanded += 1
                        break

            if track.person_id == 'unknown':
                pass1_unknown_tids.append(tid)

        # Execute LLM calls in parallel batches
        with ThreadPoolExecutor(max_workers=LLM_CONCURRENCY) as executor:
            futures = [executor.submit(_llm_match_one, item) for item in needs_llm]
            for future in as_completed(futures):
                try:
                    future.result()
                except Exception as e:
                    logger.error(f"LLM match error: {e}")

        logger.info(f"Phase 2 done: {gallery_expanded} gallery expansions, "
                    f"{len(pass1_unknown_tids)} unknown tracks remaining")

        # Log gallery sizes
        for pid in self.library.all_person_ids():
            pdata = self.library.persons.get(pid, {})
            n_sface = len(pdata.get('sface_embeddings', []))
            n_trad = len(pdata.get('embeddings', []))
            name = self.library.get_person_name(pid)
            logger.info(f"  Gallery {pid} ({name}): {n_sface} sface, {n_trad} trad embeddings")

        # ═══════════ PHASE 3: Re-match unknowns with expanded gallery ═══════════
        if not pass1_unknown_tids:
            logger.info("Phase 3 skipped: no unknown tracks")
            logger.info(f"Matching complete: total LLM calls: {self.llm.get_call_count()}")
            return

        logger.info(f"=== PHASE 3: Re-matching {len(pass1_unknown_tids)} unknown tracks ===")
        rematched = 0

        for tid in pass1_unknown_tids:
            track = self.tracks[tid]
            dets = track.detections
            if not dets:
                continue

            avg_emb, use_sface = self._compute_track_embedding(track)
            if avg_emb is not None:
                emb_pid, emb_conf = self.library.match_embedding(avg_emb, use_sface=use_sface)
            else:
                emb_pid, emb_conf = 'unknown', 0.0

            if emb_pid != 'unknown' and emb_conf >= 0.35:
                track.person_id = emb_pid
                track.assign_confidence = emb_conf
                track.assign_method = 'pass2_emb_expanded'
                rematched += 1
                logger.info(f"Track {tid} ({len(dets)} dets): "
                            f"Phase 3 re-matched -> {emb_pid}({emb_conf:.3f})")

        logger.info(f"Phase 3 done: {rematched} re-matched")
        logger.info(f"Matching complete: total LLM calls: {self.llm.get_call_count()}")

    def _interpolate_bbox(self, bbox_a: List[int], bbox_b: List[int], alpha: float) -> List[int]:
        return [
            int(round((1.0 - alpha) * bbox_a[0] + alpha * bbox_b[0])),
            int(round((1.0 - alpha) * bbox_a[1] + alpha * bbox_b[1])),
            int(round((1.0 - alpha) * bbox_a[2] + alpha * bbox_b[2])),
            int(round((1.0 - alpha) * bbox_a[3] + alpha * bbox_b[3])),
        ]

    def _build_frame_results(self, fps: float, total_frames: int) -> list:
        """Build per-frame results with interpolation."""
        frame_map: Dict[int, List[dict]] = defaultdict(list)
        max_interp_gap = max(2, Config.FRAME_SAMPLE_INTERVAL * 2)

        for tid, track in self.tracks.items():
            if not track.person_id or track.person_id == 'unknown':
                continue
            dets = sorted(track.detections, key=lambda d: d.frame_idx)
            if not dets:
                continue

            for det in dets:
                frame_map[det.frame_idx].append({
                    'person_id': track.person_id,
                    'bbox': [int(v) for v in det.bbox],
                    'confidence': float(round(track.assign_confidence, 3)),
                    'track_id': int(tid),
                    'interpolated': False
                })

            for prev_det, next_det in zip(dets, dets[1:]):
                gap = next_det.frame_idx - prev_det.frame_idx
                if gap <= 1 or gap > max_interp_gap:
                    continue
                for fi in range(prev_det.frame_idx + 1, next_det.frame_idx):
                    if fi >= total_frames:
                        break
                    alpha = (fi - prev_det.frame_idx) / gap
                    frame_map[fi].append({
                        'person_id': track.person_id,
                        'bbox': self._interpolate_bbox(prev_det.bbox, next_det.bbox, alpha),
                        'confidence': float(round(track.assign_confidence, 3)),
                        'track_id': int(tid),
                        'interpolated': True
                    })

        results = []
        for frame_idx in sorted(frame_map.keys()):
            if frame_idx < 0 or frame_idx >= total_frames:
                continue
            # Deduplicate: first by track_id, then by person_id (keep highest confidence)
            by_track: Dict[int, dict] = {}
            for item in frame_map[frame_idx]:
                track_id = item.get('track_id')
                existing = by_track.get(track_id)
                if existing is None:
                    by_track[track_id] = item
                elif existing.get('interpolated', False) and not item.get('interpolated', False):
                    by_track[track_id] = item

            # Deduplicate by person_id: same person from different tracks → keep best
            by_person: Dict[str, dict] = {}
            for item in by_track.values():
                pid = item.get('person_id', 'unknown')
                existing = by_person.get(pid)
                if existing is None:
                    by_person[pid] = item
                else:
                    # Prefer non-interpolated over interpolated
                    if existing.get('interpolated', False) and not item.get('interpolated', False):
                        by_person[pid] = item
                    # Prefer higher confidence
                    elif item.get('confidence', 0) > existing.get('confidence', 0):
                        by_person[pid] = item
            persons = sorted(by_person.values(), key=lambda x: x.get('person_id', ''))
            timestamp_ms = int(round(frame_idx / fps * 1000))
            results.append({
                'frame_idx': int(frame_idx),
                'timestamp_ms': int(timestamp_ms),
                'persons': persons
            })
        return results

    def _merge_segments(self, frame_results: list, fps: float) -> dict:
        person_frames: Dict[str, List[Tuple[int, int]]] = defaultdict(list)
        for frame_result in frame_results:
            frame_idx = frame_result.get('frame_idx', -1)
            ts_ms = frame_result.get('timestamp_ms', 0)
            seen = set()
            for person in frame_result.get('persons', []):
                person_id = person.get('person_id')
                if not person_id or person_id == 'unknown' or person_id in seen:
                    continue
                seen.add(person_id)
                person_frames[person_id].append((frame_idx, ts_ms))

        person_segments = {}
        gap_frames = max(2, Config.FRAME_SAMPLE_INTERVAL * 2)
        frame_ms = max(1, int(round(1000.0 / max(fps, 1e-6))))

        for pid, frames in person_frames.items():
            frames_sorted = sorted(set(frames), key=lambda x: x[0])
            if not frames_sorted:
                continue
            segments = []
            seg_start_frame, seg_start_ms = frames_sorted[0]
            seg_end_frame, seg_end_ms = frames_sorted[0]

            for frame_idx, ts_ms in frames_sorted[1:]:
                if frame_idx - seg_end_frame <= gap_frames:
                    seg_end_frame = frame_idx
                    seg_end_ms = ts_ms
                    continue
                frame_count = seg_end_frame - seg_start_frame + 1
                duration_ms = max(frame_ms, seg_end_ms - seg_start_ms + frame_ms)
                segments.append(AppearanceSegment(
                    start_frame=seg_start_frame, end_frame=seg_end_frame,
                    start_ms=seg_start_ms, end_ms=seg_end_ms,
                    frame_count=frame_count, duration_ms=duration_ms
                ))
                seg_start_frame, seg_start_ms = frame_idx, ts_ms
                seg_end_frame, seg_end_ms = frame_idx, ts_ms

            frame_count = seg_end_frame - seg_start_frame + 1
            duration_ms = max(frame_ms, seg_end_ms - seg_start_ms + frame_ms)
            segments.append(AppearanceSegment(
                start_frame=seg_start_frame, end_frame=seg_end_frame,
                start_ms=seg_start_ms, end_ms=seg_end_ms,
                frame_count=frame_count, duration_ms=duration_ms
            ))
            person_segments[pid] = [asdict(seg) for seg in segments]

        return person_segments

    def _compute_stats(self, person_segments: dict, total_duration_ms: int,
                       fps: float, frame_results: list, total_frames: int) -> dict:
        stats = {
            'video_duration_ms': total_duration_ms,
            'video_duration_s': round(total_duration_ms / 1000, 2),
            'fps': fps,
            'frame_count': total_frames,
            'sample_interval': Config.FRAME_SAMPLE_INTERVAL,
            'total_tracks': len(self.tracks),
            'known_persons': len(person_segments),
            'identified_frame_count': len(frame_results),
            'identified_coverage_ratio': round(len(frame_results) / total_frames, 4) if total_frames > 0 else 0.0,
            'llm_api_calls': self.llm.get_call_count(),
            'persons': {}
        }

        for pid, segments in person_segments.items():
            appear_ms = int(sum(s.get('duration_ms', 0) for s in segments))
            appear_frames = int(sum(s.get('frame_count', 0) for s in segments))
            person_name = self.library.get_person_name(pid)
            stats['persons'][pid] = {
                'person_name': person_name,
                'total_appearance_ms': appear_ms,
                'total_appearance_s': round(appear_ms / 1000, 2),
                'total_appearance_frames': appear_frames,
                'segment_count': len(segments),
                'appearance_ratio': round(appear_ms / total_duration_ms, 4) if total_duration_ms > 0 else 0
            }

        stats['persons'] = dict(sorted(
            stats['persons'].items(),
            key=lambda x: -x[1]['total_appearance_ms']
        ))

        if len(stats['persons']) > 1:
            ratios = [v['appearance_ratio'] for v in stats['persons'].values()]
            std_dev = float(np.std(ratios))
            stats['balance_analysis'] = {
                'max_ratio': round(max(ratios), 4),
                'min_ratio': round(min(ratios), 4),
                'std_dev': round(std_dev, 4),
                'is_balanced': std_dev < 0.1
            }

        return stats


# ─────────────────────────────────────────────────────
# Entry Point
# ─────────────────────────────────────────────────────
def main():
    import sys

    base_dir = Path(__file__).parent
    default_video = r'C:\Users\huang\Videos\消失的妻子一卡样片\14.mp4'
    default_library = base_dir / 'person_library'
    if not default_library.exists():
        default_library = base_dir / 'person_library_template'
    default_output = base_dir / 'output'

    video_path = sys.argv[1] if len(sys.argv) > 1 else default_video
    library_dir = sys.argv[2] if len(sys.argv) > 2 else str(default_library)
    output_dir = sys.argv[3] if len(sys.argv) > 3 else str(default_output)

    logger.info("=" * 60)
    logger.info("Video Person Recognition Pipeline")
    logger.info(f"Video: {video_path}")
    logger.info(f"Library: {library_dir}")
    logger.info(f"Output: {output_dir}")
    logger.info("=" * 60)

    pipeline = VideoPipeline(video_path, library_dir, output_dir)
    person_segments, frame_results, stats = pipeline.run()

    print("\n" + "=" * 60)
    print("FINAL SUMMARY")
    print("=" * 60)
    print(f"Video duration: {stats['video_duration_s']}s")
    print(f"Total tracks: {stats['total_tracks']}")
    print(f"Known persons: {stats['known_persons']}")
    print(f"LLM API calls: {stats.get('llm_api_calls', 'N/A')}")
    print()

    print("Per-person stats:")
    for pid, pstats in stats['persons'].items():
        ratio_pct = pstats['appearance_ratio'] * 100
        name = pstats.get('person_name', pid)
        print(f"  {pid} ({name}): {pstats['total_appearance_s']}s "
              f"({ratio_pct:.1f}%) | {pstats['segment_count']} segments")

    if 'balance_analysis' in stats:
        ba = stats['balance_analysis']
        balanced = "balanced" if ba['is_balanced'] else "unbalanced"
        print(f"\nBalance analysis: {balanced} (std={ba['std_dev']:.3f})")

    print(f"\nResults saved in: {output_dir}/results/")
    print("=" * 60)

    return person_segments, frame_results, stats


if __name__ == '__main__':
    main()
