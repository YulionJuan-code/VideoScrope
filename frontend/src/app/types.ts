export interface Video {
  id: string;
  fileName: string;
  duration: number;
  resolution: string;
  fileSize: number;
  uploadTime: string;
  thumbnail?: string;
}

export interface Character {
  id: string;
  name: string;
  avatar?: string;
  photos: string[];
  color: string;
}

export interface CharacterLibrary {
  id: string;
  name: string;
  characters: Character[];
  createdTime: string;
}

export type TaskStatus = 'pending' | 'running' | 'completed' | 'failed' | 'cancelled';

export interface Task {
  id: string;
  videoId: string;
  libraryId: string;
  status: TaskStatus;
  progress: number;
  stage?: string;
  startTime: string;
  endTime?: string;
  errorMessage?: string;
}

export interface TimeSegment {
  characterId: string;
  startTime: number; // seconds
  endTime: number; // seconds
}

export interface CharacterStatistics {
  characterId: string;
  characterName: string;
  totalDuration: number; // seconds
  appearanceCount: number;
  ratio: number; // percentage
  color: string;
}

export interface AnalysisResult {
  id: string;
  taskId: string;
  videoId: string;
  libraryId: string;
  segments: TimeSegment[];
  statistics: CharacterStatistics[];
  balance: {
    maxRatio: number;
    minRatio: number;
    standardDeviation: number;
    isBalanced: boolean;
  };
}

export const CHARACTER_COLORS = [
  '#F5222D', // 红
  '#1890FF', // 蓝
  '#52C41A', // 绿
  '#FA8C16', // 橙
  '#722ED1', // 紫
  '#13C2C2', // 青
  '#EB2F96', // 粉
  '#A0D911', // 黄绿
  '#FA541C', // 火山橙
  '#2F54EB', // 极客蓝
];
