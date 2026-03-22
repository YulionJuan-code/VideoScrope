# VideoScope

AI-powered video character recognition and appearance timeline analysis system for short dramas.

VideoScope automatically detects and identifies characters in video content, generating precise appearance timelines and statistical reports. It combines multiple recognition techniques — YuNet face detection, SFace deep embeddings, HOG body detection, and multimodal LLM verification — to handle complex scenarios including occlusion, side angles, back views, and lighting changes.

## Features

- **Multi-algorithm recognition**: Face detection + face embedding + body detection + LLM verification
- **Interactive timeline**: Gantt chart visualization of character appearances with video sync
- **Statistics dashboard**: Pie charts, bar charts, and balance analysis for screen time
- **Character library**: Manage reference photos for each character
- **Multi-LLM support**: Configure Moonshot, OpenAI, Anthropic, DeepSeek, ZhiPu, or custom providers
- **Bilingual UI**: Chinese / English interface

## Architecture

```
VideoScope/
├── video_pipeline.py      # Core engine: frame extraction, detection, tracking, matching
├── server.py              # FastAPI backend server
├── run.py                 # CLI entry point
├── frontend/              # React + TypeScript + Ant Design web UI
│   ├── src/app/pages/     # Dashboard, Videos, Libraries, Tasks, Results, Settings
│   ├── src/app/api.ts     # API client
│   └── src/app/types.ts   # TypeScript type definitions
├── models/                # ONNX models (downloaded separately)
├── person_library_template/  # Sample character library
├── scripts/               # Utility scripts
└── .env.example           # Configuration template
```

## Quick Start

### Prerequisites

- Python 3.10+
- Node.js 18+

### 1. Clone and setup

```bash
git clone https://github.com/yourname/VideoScope.git
cd VideoScope

# Python dependencies
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install fastapi uvicorn opencv-python numpy scikit-learn scipy pillow python-multipart python-dotenv aiofiles

# Frontend dependencies
cd frontend
npm install
cd ..
```

### 2. Download models

```bash
python scripts/download_models.py
```

### 3. Configure

```bash
cp .env.example .env
# Edit .env with your LLM API key, or configure via the Settings page
```

### 4. Run

```bash
# Terminal 1: Backend
uvicorn server:app --host 0.0.0.0 --port 8000 --reload

# Terminal 2: Frontend
cd frontend
npm run dev
```

Open http://localhost:5173 in your browser.

### CLI Mode

```bash
python run.py <video_path> [library_dir] [output_dir]
```

## Recognition Pipeline

```
Frame Extraction → Face Detection (YuNet DNN)
                 → Body Detection (HOG)
                       ↓
                 MOT Tracking (IoU)
                       ↓
                 Track Splitting (embedding-based)
                       ↓
                 Two-Pass Matching:
                   Pass 1: Embedding match → Gallery expansion
                   Pass 2: Re-match unknowns
                       ↓
                 LLM Verification (ambiguous cases)
                       ↓
                 Segment Merging → Results
```

## Output

Results are saved to `output/results/`:

| File | Description |
|------|-------------|
| `person_segments.json` | Character appearance time ranges |
| `frame_results.json` | Per-frame detection results |
| `statistics.json` | Aggregate stats and balance analysis |
| `full_report.json` | Combined report |

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | FastAPI, Python, OpenCV, NumPy, scikit-learn |
| Frontend | React 18, TypeScript, Vite, Ant Design, ECharts |
| Detection | YuNet (DNN), SFace (128-d embeddings), HOG |
| Tracking | IoU-based MOT with embedding-based track splitting |
| LLM | Multi-provider support (Moonshot, OpenAI, Anthropic, etc.) |

## License

MIT
