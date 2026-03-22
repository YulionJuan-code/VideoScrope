import { useState, useEffect } from 'react';
import { Card, Row, Col, Statistic, Table, Tag, Button } from 'antd';
import { useTranslation } from 'react-i18next';
import { Video, Users, CheckCircle, Clock, Upload, FolderPlus, PlayCircle } from 'lucide-react';
import { Link } from 'react-router';
import { getVideos, getLibraries, getTasks } from '../api';
import type { Video as VideoType, CharacterLibrary, Task } from '../types';

export function Dashboard() {
  const { t } = useTranslation();
  const [videos, setVideos] = useState<VideoType[]>([]);
  const [libraries, setLibraries] = useState<CharacterLibrary[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);

  useEffect(() => {
    getVideos().then(setVideos);
    getLibraries().then(setLibraries);
    getTasks().then(setTasks);
  }, []);

  const completedTasks = tasks.filter(task => task.status === 'completed').length;
  const totalTime = tasks
    .filter(task => task.endTime)
    .reduce((sum, task) => {
      const start = new Date(task.startTime).getTime();
      const end = new Date(task.endTime!).getTime();
      return sum + (end - start);
    }, 0);
  const totalMinutes = Math.floor(totalTime / 60000);

  const quickActions = [
    {
      title: t('uploadVideo'),
      description: '支持 MP4/AVI/MOV，最大 2GB',
      icon: <Upload size={40} style={{ color: '#1677FF' }} />,
      link: '/videos',
    },
    {
      title: t('createLibrary'),
      description: '创建角色人物库，上传参考照片',
      icon: <FolderPlus size={40} style={{ color: '#52C41A' }} />,
      link: '/libraries',
    },
    {
      title: t('startAnalysis'),
      description: '选择视频和人物库开始分析',
      icon: <PlayCircle size={40} style={{ color: '#FA8C16' }} />,
      link: '/tasks',
    },
  ];

  const recentTasksColumns = [
    {
      title: t('video'),
      dataIndex: 'videoId',
      key: 'video',
      render: (videoId: string) => {
        const video = videos.find(v => v.id === videoId);
        return video?.fileName || '-';
      },
    },
    {
      title: t('status'),
      dataIndex: 'status',
      key: 'status',
      render: (status: string) => {
        const statusConfig: any = {
          pending: { color: 'gold', text: t('pending') },
          running: { color: 'blue', text: t('running') },
          completed: { color: 'green', text: t('completed') },
          failed: { color: 'red', text: t('failed') },
        };
        return <Tag color={statusConfig[status]?.color}>{statusConfig[status]?.text}</Tag>;
      },
    },
    {
      title: t('progress'),
      dataIndex: 'progress',
      key: 'progress',
      render: (progress: number) => `${progress}%`,
    },
    {
      title: t('startTime'),
      dataIndex: 'startTime',
      key: 'startTime',
    },
    {
      title: t('actions'),
      key: 'actions',
      render: (_: any, record: any) => {
        if (record.status === 'completed') {
          return (
            <Link to={`/results/${record.id}`}>
              <Button type="link">{t('viewResults')}</Button>
            </Link>
          );
        }
        return '-';
      },
    },
  ];

  return (
    <div>
      {/* Quick Actions */}
      <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
        {quickActions.map((action, index) => (
          <Col xs={24} sm={12} lg={8} key={index}>
            <Link to={action.link}>
              <Card hoverable style={{ height: '100%' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
                  <div>{action.icon}</div>
                  <div style={{ flex: 1 }}>
                    <div style={{ fontSize: 16, fontWeight: 600, marginBottom: 4 }}>
                      {action.title}
                    </div>
                    <div style={{ fontSize: 12, color: '#666' }}>
                      {action.description}
                    </div>
                  </div>
                </div>
              </Card>
            </Link>
          </Col>
        ))}
      </Row>

      {/* Statistics Overview */}
      <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
        <Col xs={12} sm={12} lg={6}>
          <Card>
            <Statistic
              title={t('videosUploaded')}
              value={videos.length}
              prefix={<Video size={20} />}
              valueStyle={{ color: '#1677FF' }}
            />
          </Card>
        </Col>
        <Col xs={12} sm={12} lg={6}>
          <Card>
            <Statistic
              title={t('charactersLibraries')}
              value={libraries.length}
              prefix={<Users size={20} />}
              valueStyle={{ color: '#52C41A' }}
            />
          </Card>
        </Col>
        <Col xs={12} sm={12} lg={6}>
          <Card>
            <Statistic
              title={t('completedTasks')}
              value={completedTasks}
              prefix={<CheckCircle size={20} />}
              valueStyle={{ color: '#FA8C16' }}
            />
          </Card>
        </Col>
        <Col xs={12} sm={12} lg={6}>
          <Card>
            <Statistic
              title={t('totalAnalysisTime')}
              value={totalMinutes}
              suffix={t('minutes')}
              prefix={<Clock size={20} />}
              valueStyle={{ color: '#722ED1' }}
            />
          </Card>
        </Col>
      </Row>

      {/* Recent Tasks */}
      <Card title={t('recentTasks')}>
        <Table
          columns={recentTasksColumns}
          dataSource={tasks.slice(0, 5)}
          rowKey="id"
          pagination={false}
        />
      </Card>
    </div>
  );
}
