import { Video, CharacterLibrary, Task, AnalysisResult, CHARACTER_COLORS, Character } from './types';

// Mock videos
export const mockVideos: Video[] = [
  {
    id: '1',
    fileName: '14.mp4',
    duration: 229, // 3:49
    resolution: '1920x1080',
    fileSize: 256000000,
    uploadTime: '2026-03-20 14:30:00',
  },
  {
    id: '2',
    fileName: 'drama_episode_02.mp4',
    duration: 320,
    resolution: '1920x1080',
    fileSize: 384000000,
    uploadTime: '2026-03-19 10:15:00',
  },
  {
    id: '3',
    fileName: 'short_drama_pilot.mp4',
    duration: 180,
    resolution: '1280x720',
    fileSize: 128000000,
    uploadTime: '2026-03-18 16:45:00',
  },
];

// Generate character photos using placeholder
const generateCharacterPhotos = (count: number, seed: string): string[] => {
  return Array.from({ length: count }, (_, i) => 
    `https://api.dicebear.com/7.x/avataaars/svg?seed=${seed}-${i}`
  );
};

// Mock character libraries
export const mockLibraries: CharacterLibrary[] = [
  {
    id: '1',
    name: '都市情感剧人物库',
    createdTime: '2026-03-15 09:00:00',
    characters: [
      { id: 'c1', name: '女1', photos: generateCharacterPhotos(3, 'female1'), color: CHARACTER_COLORS[0] },
      { id: 'c2', name: '男1', photos: generateCharacterPhotos(2, 'male1'), color: CHARACTER_COLORS[1] },
      { id: 'c3', name: '男2', photos: generateCharacterPhotos(2, 'male2'), color: CHARACTER_COLORS[2] },
      { id: 'c4', name: '女2', photos: generateCharacterPhotos(1, 'female2'), color: CHARACTER_COLORS[3] },
      { id: 'c5', name: '男3', photos: generateCharacterPhotos(2, 'male3'), color: CHARACTER_COLORS[4] },
      { id: 'c6', name: '男4', photos: generateCharacterPhotos(1, 'male4'), color: CHARACTER_COLORS[5] },
      { id: 'c7', name: '男5', photos: generateCharacterPhotos(2, 'male5'), color: CHARACTER_COLORS[6] },
      { id: 'c8', name: '男6', photos: generateCharacterPhotos(1, 'male6'), color: CHARACTER_COLORS[7] },
      { id: 'c9', name: '男7', photos: generateCharacterPhotos(1, 'male7'), color: CHARACTER_COLORS[8] },
      { id: 'c10', name: '男8', photos: generateCharacterPhotos(2, 'male8'), color: CHARACTER_COLORS[9] },
    ],
  },
  {
    id: '2',
    name: '古装武侠剧人物库',
    createdTime: '2026-03-10 14:20:00',
    characters: [
      { id: 'c11', name: '女主', photos: generateCharacterPhotos(4, 'heroine'), color: CHARACTER_COLORS[0] },
      { id: 'c12', name: '男主', photos: generateCharacterPhotos(4, 'hero'), color: CHARACTER_COLORS[1] },
      { id: 'c13', name: '反派', photos: generateCharacterPhotos(2, 'villain'), color: CHARACTER_COLORS[2] },
      { id: 'c14', name: '师父', photos: generateCharacterPhotos(1, 'master'), color: CHARACTER_COLORS[3] },
    ],
  },
];

// Mock tasks
export const mockTasks: Task[] = [
  {
    id: 't1',
    videoId: '1',
    libraryId: '1',
    status: 'completed',
    progress: 100,
    startTime: '2026-03-20 15:00:00',
    endTime: '2026-03-20 15:16:00',
  },
  {
    id: 't2',
    videoId: '2',
    libraryId: '1',
    status: 'running',
    progress: 65,
    stage: '人物匹配中',
    startTime: '2026-03-22 10:00:00',
  },
  {
    id: 't3',
    videoId: '3',
    libraryId: '2',
    status: 'pending',
    progress: 0,
    startTime: '2026-03-22 10:30:00',
  },
];

// Generate mock segments for characters
const generateSegments = (characters: Character[], totalDuration: number) => {
  const segments = [];
  
  for (const char of characters) {
    // Random number of appearances (3-8)
    const appearanceCount = Math.floor(Math.random() * 6) + 3;
    const segmentDuration = 5 + Math.random() * 15; // 5-20 seconds per segment
    
    for (let i = 0; i < appearanceCount; i++) {
      const startTime = Math.random() * (totalDuration - segmentDuration);
      segments.push({
        characterId: char.id,
        startTime: Math.floor(startTime),
        endTime: Math.floor(startTime + segmentDuration),
      });
    }
  }
  
  // Sort by start time
  return segments.sort((a, b) => a.startTime - b.startTime);
};

// Calculate statistics from segments
const calculateStatistics = (segments: any[], characters: Character[], totalDuration: number) => {
  const stats = characters.map(char => {
    const charSegments = segments.filter(s => s.characterId === char.id);
    const totalDuration = charSegments.reduce((sum, s) => sum + (s.endTime - s.startTime), 0);
    
    return {
      characterId: char.id,
      characterName: char.name,
      totalDuration,
      appearanceCount: charSegments.length,
      ratio: 0,
      color: char.color,
    };
  });
  
  const totalTime = stats.reduce((sum, s) => sum + s.totalDuration, 0);
  stats.forEach(s => {
    s.ratio = totalTime > 0 ? (s.totalDuration / totalTime) * 100 : 0;
  });
  
  return stats.sort((a, b) => b.totalDuration - a.totalDuration);
};

// Mock analysis results
const library1 = mockLibraries[0];
const video1 = mockVideos[0];
const segments = generateSegments(library1.characters, video1.duration);
const statistics = calculateStatistics(segments, library1.characters, video1.duration);

const ratios = statistics.map(s => s.ratio);
const maxRatio = Math.max(...ratios);
const minRatio = Math.min(...ratios);
const avgRatio = ratios.reduce((a, b) => a + b, 0) / ratios.length;
const variance = ratios.reduce((sum, r) => sum + Math.pow(r - avgRatio, 2), 0) / ratios.length;
const standardDeviation = Math.sqrt(variance);

export const mockResults: AnalysisResult[] = [
  {
    id: 'r1',
    taskId: 't1',
    videoId: '1',
    libraryId: '1',
    segments,
    statistics,
    balance: {
      maxRatio,
      minRatio,
      standardDeviation,
      isBalanced: standardDeviation < 5,
    },
  },
];