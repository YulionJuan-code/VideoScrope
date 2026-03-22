import { useState, useEffect } from 'react';
import { Card, Table, Tag, Button, Progress, Space, Modal, Select, message } from 'antd';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { Plus, Eye, X } from 'lucide-react';
import { getTasks, getVideos, getLibraries, createTask } from '../api';
import type { Video, CharacterLibrary, Task } from '../types';

export function Tasks() {
  const { t } = useTranslation();
  const [tasks, setTasks] = useState<Task[]>([]);
  const [videos, setVideos] = useState<Video[]>([]);
  const [libraries, setLibraries] = useState<CharacterLibrary[]>([]);
  const [modalOpen, setModalOpen] = useState(false);
  const [selectedVideoId, setSelectedVideoId] = useState<string>('');
  const [selectedLibraryId, setSelectedLibraryId] = useState<string>('');

  const loadData = async () => {
    const [t, v, l] = await Promise.all([getTasks(), getVideos(), getLibraries()]);
    setTasks(t);
    setVideos(v);
    setLibraries(l);
  };

  useEffect(() => {
    loadData();
    // Poll for running tasks
    const interval = setInterval(loadData, 5000);
    return () => clearInterval(interval);
  }, []);

  const handleCreateTask = async () => {
    if (!selectedVideoId || !selectedLibraryId) {
      message.warning('请选择视频和人物库');
      return;
    }
    try {
      await createTask(selectedVideoId, selectedLibraryId);
      message.success('分析任务已创建');
      setModalOpen(false);
      loadData();
    } catch (err: any) {
      message.error(err.message);
    }
  };

  const columns = [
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
          cancelled: { color: 'default', text: '已取消' },
        };
        const config = statusConfig[status] || { color: 'default', text: status };
        return <Tag color={config.color}>{config.text}</Tag>;
      },
    },
    {
      title: t('video'),
      dataIndex: 'videoId',
      key: 'video',
      render: (videoId: string) => {
        const video = videos.find(v => v.id === videoId);
        return video?.fileName || videoId;
      },
    },
    {
      title: t('library'),
      dataIndex: 'libraryId',
      key: 'library',
      render: (libraryId: string) => {
        const library = libraries.find(lib => lib.id === libraryId);
        return library?.name || libraryId;
      },
    },
    {
      title: t('progress'),
      dataIndex: 'progress',
      key: 'progress',
      render: (progress: number, record: any) => (
        <div style={{ width: 200 }}>
          <Progress
            percent={progress}
            size="small"
            status={record.status === 'failed' ? 'exception' : undefined}
          />
          {record.stage && (
            <div style={{ fontSize: 12, color: '#666', marginTop: 4 }}>
              {record.stage}
            </div>
          )}
        </div>
      ),
    },
    {
      title: t('startTime'),
      dataIndex: 'startTime',
      key: 'startTime',
    },
    {
      title: t('actions'),
      key: 'actions',
      render: (_: any, record: any) => (
        <Space>
          {record.status === 'completed' && (
            <Link to={`/results/${record.id}`}>
              <Button type="link" icon={<Eye size={16} />}>
                {t('viewResults')}
              </Button>
            </Link>
          )}
          {record.status === 'running' && (
            <Button type="link" danger icon={<X size={16} />}>
              {t('cancel')}
            </Button>
          )}
        </Space>
      ),
    },
  ];

  return (
    <div>
      <div style={{ marginBottom: 24 }}>
        <Button type="primary" icon={<Plus size={16} />} onClick={() => setModalOpen(true)}>
          {t('newTask')}
        </Button>
      </div>

      <Card>
        <Table
          columns={columns}
          dataSource={tasks}
          rowKey="id"
          pagination={{ pageSize: 10 }}
        />
      </Card>

      <Modal
        title="新建分析任务"
        open={modalOpen}
        onOk={handleCreateTask}
        onCancel={() => setModalOpen(false)}
        okText="开始分析"
      >
        <div style={{ marginBottom: 16 }}>
          <div style={{ marginBottom: 8 }}>选择视频：</div>
          <Select
            style={{ width: '100%' }}
            placeholder="选择要分析的视频"
            value={selectedVideoId || undefined}
            onChange={setSelectedVideoId}
            options={videos.map(v => ({ label: v.fileName, value: v.id }))}
          />
        </div>
        <div>
          <div style={{ marginBottom: 8 }}>选择人物库：</div>
          <Select
            style={{ width: '100%' }}
            placeholder="选择人物库"
            value={selectedLibraryId || undefined}
            onChange={setSelectedLibraryId}
            options={libraries.map(l => ({ label: l.name, value: l.id }))}
          />
        </div>
      </Modal>
    </div>
  );
}
