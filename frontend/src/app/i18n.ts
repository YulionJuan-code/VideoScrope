import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';

const resources = {
  zh: {
    translation: {
      // Navigation
      dashboard: '工作台',
      videos: '视频管理',
      libraries: '人物库',
      tasks: '分析任务',
      results: '分析结果',
      settings: '设置',
      
      // Dashboard
      uploadVideo: '上传视频',
      createLibrary: '新建人物库',
      startAnalysis: '开始分析',
      videosUploaded: '已上传视频',
      charactersLibraries: '人物库',
      completedTasks: '已完成任务',
      totalAnalysisTime: '总分析时长',
      recentTasks: '最近任务',
      viewResults: '查看结果',
      
      // Videos
      videoManagement: '视频管理',
      uploadNewVideo: '上传视频',
      search: '搜索',
      fileName: '文件名',
      duration: '时长',
      resolution: '分辨率',
      fileSize: '文件大小',
      uploadTime: '上传时间',
      analyze: '分析',
      delete: '删除',
      
      // Libraries
      libraryManagement: '人物库管理',
      createNewLibrary: '新建人物库',
      libraryName: '人物库名称',
      charactersCount: '角色数量',
      createdTime: '创建时间',
      addCharacter: '添加角色',
      characterName: '角色名称',
      referencePhotos: '参考照片',
      uploadPhoto: '上传照片',
      editName: '编辑名称',
      deleteCharacter: '删除角色',
      
      // Tasks
      taskList: '任务列表',
      newTask: '新建任务',
      status: '状态',
      video: '视频',
      library: '人物库',
      progress: '进度',
      timeUsed: '耗时',
      actions: '操作',
      viewLog: '查看日志',
      cancel: '取消',
      pending: '等待中',
      running: '运行中',
      completed: '已完成',
      failed: '失败',
      
      // Results
      analysisResults: '分析结果',
      videoPlayer: '视频播放器',
      statistics: '统计面板',
      timeline: '出场时间轴',
      appearanceRatio: '出场占比',
      appearanceDuration: '出场时长',
      balanceAnalysis: '均衡度分析',
      filterCharacters: '筛选角色',
      selectAll: '全选',
      deselectAll: '反选',
      exportResults: '导出结果',
      
      // Settings
      systemSettings: '系统设置',
      language: '界面语言',
      chinese: '中文',
      english: 'English',
      theme: '主题模式',
      light: '浅色',
      dark: '深色',
      samplingInterval: '帧采样间隔',
      detectionConfidence: '人脸检测置信度',
      llmTimeout: 'LLM超时时间',
      
      // Common
      save: '保存',
      confirm: '确认',
      close: '关闭',
      edit: '编辑',
      create: '创建',
      submit: '提交',
      loading: '加载中...',
      noData: '暂无数据',
      seconds: '秒',
      minutes: '分钟',
      hours: '小时',
      startTime: '开始时间',
    }
  },
  en: {
    translation: {
      // Navigation
      dashboard: 'Dashboard',
      videos: 'Videos',
      libraries: 'Libraries',
      tasks: 'Tasks',
      results: 'Results',
      settings: 'Settings',
      
      // Dashboard
      uploadVideo: 'Upload Video',
      createLibrary: 'Create Library',
      startAnalysis: 'Start Analysis',
      videosUploaded: 'Videos Uploaded',
      charactersLibraries: 'Character Libraries',
      completedTasks: 'Completed Tasks',
      totalAnalysisTime: 'Total Analysis Time',
      recentTasks: 'Recent Tasks',
      viewResults: 'View Results',
      
      // Videos
      videoManagement: 'Video Management',
      uploadNewVideo: 'Upload Video',
      search: 'Search',
      fileName: 'File Name',
      duration: 'Duration',
      resolution: 'Resolution',
      fileSize: 'File Size',
      uploadTime: 'Upload Time',
      analyze: 'Analyze',
      delete: 'Delete',
      
      // Libraries
      libraryManagement: 'Character Library Management',
      createNewLibrary: 'Create New Library',
      libraryName: 'Library Name',
      charactersCount: 'Characters Count',
      createdTime: 'Created Time',
      addCharacter: 'Add Character',
      characterName: 'Character Name',
      referencePhotos: 'Reference Photos',
      uploadPhoto: 'Upload Photo',
      editName: 'Edit Name',
      deleteCharacter: 'Delete Character',
      
      // Tasks
      taskList: 'Task List',
      newTask: 'New Task',
      status: 'Status',
      video: 'Video',
      library: 'Library',
      progress: 'Progress',
      timeUsed: 'Time Used',
      actions: 'Actions',
      viewLog: 'View Log',
      cancel: 'Cancel',
      pending: 'Pending',
      running: 'Running',
      completed: 'Completed',
      failed: 'Failed',
      
      // Results
      analysisResults: 'Analysis Results',
      videoPlayer: 'Video Player',
      statistics: 'Statistics',
      timeline: 'Appearance Timeline',
      appearanceRatio: 'Appearance Ratio',
      appearanceDuration: 'Appearance Duration',
      balanceAnalysis: 'Balance Analysis',
      filterCharacters: 'Filter Characters',
      selectAll: 'Select All',
      deselectAll: 'Deselect All',
      exportResults: 'Export Results',
      
      // Settings
      systemSettings: 'System Settings',
      language: 'Language',
      chinese: '中文',
      english: 'English',
      theme: 'Theme Mode',
      light: 'Light',
      dark: 'Dark',
      samplingInterval: 'Sampling Interval',
      detectionConfidence: 'Detection Confidence',
      llmTimeout: 'LLM Timeout',
      
      // Common
      save: 'Save',
      confirm: 'Confirm',
      close: 'Close',
      edit: 'Edit',
      create: 'Create',
      submit: 'Submit',
      loading: 'Loading...',
      noData: 'No Data',
      seconds: 'Seconds',
      minutes: 'Minutes',
      hours: 'Hours',
      startTime: 'Start Time',
    }
  }
};

i18n
  .use(initReactI18next)
  .init({
    resources,
    lng: localStorage.getItem('language') || 'zh',
    fallbackLng: 'zh',
    interpolation: {
      escapeValue: false
    }
  });

export default i18n;