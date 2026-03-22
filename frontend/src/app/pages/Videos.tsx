import { useState, useEffect, useRef } from 'react';
import { Card, Row, Col, Button, Space, Input, Tag, Empty, Modal, message } from 'antd';
import { useTranslation } from 'react-i18next';
import { Upload, Search, Play, Trash2, FolderOpen } from 'lucide-react';
import { getVideos, uploadVideo, registerVideo, deleteVideo } from '../api';
import type { Video } from '../types';

const { Search: SearchInput } = Input;

export function Videos() {
  const { t } = useTranslation();
  const [videos, setVideos] = useState<Video[]>([]);
  const [loading, setLoading] = useState(true);
  const [registerModalOpen, setRegisterModalOpen] = useState(false);
  const [registerPath, setRegisterPath] = useState('');
  const fileInputRef = useRef<HTMLInputElement>(null);

  const loadVideos = async () => {
    setLoading(true);
    try {
      const data = await getVideos();
      setVideos(data);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadVideos(); }, []);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      await uploadVideo(file);
      message.success('视频上传成功');
      loadVideos();
    } catch (err: any) {
      message.error(err.message);
    }
  };

  const handleRegister = async () => {
    if (!registerPath.trim()) return;
    try {
      await registerVideo(registerPath.trim());
      message.success('视频注册成功');
      setRegisterModalOpen(false);
      setRegisterPath('');
      loadVideos();
    } catch (err: any) {
      message.error(err.message);
    }
  };

  const handleDelete = async (id: string) => {
    await deleteVideo(id);
    loadVideos();
  };

  const formatDuration = (seconds: number) => {
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    return `${mins}:${secs.toString().padStart(2, '0')}`;
  };

  const formatFileSize = (bytes: number) => {
    const mb = bytes / (1024 * 1024);
    return `${mb.toFixed(0)} MB`;
  };

  return (
    <div>
      <div style={{ marginBottom: 24, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <Space>
          <input
            type="file"
            accept="video/*"
            ref={fileInputRef}
            style={{ display: 'none' }}
            onChange={handleUpload}
          />
          <Button type="primary" icon={<Upload size={16} />} onClick={() => fileInputRef.current?.click()}>
            {t('uploadNewVideo')}
          </Button>
          <Button icon={<FolderOpen size={16} />} onClick={() => setRegisterModalOpen(true)}>
            注册本地视频
          </Button>
        </Space>
        <SearchInput
          placeholder={t('search')}
          prefix={<Search size={16} />}
          style={{ width: 300 }}
        />
      </div>

      {videos.length === 0 ? (
        <Card>
          <Empty description={loading ? '加载中...' : t('noData')} />
        </Card>
      ) : (
        <Row gutter={[16, 16]}>
          {videos.map((video) => (
            <Col xs={24} sm={12} lg={8} key={video.id}>
              <Card
                hoverable
                cover={
                  <div style={{
                    height: 180,
                    background: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    color: '#fff',
                    fontSize: 48
                  }}>
                    <Play size={64} />
                  </div>
                }
                actions={[
                  <Button type="text" icon={<Play size={16} />} key="analyze">
                    {t('analyze')}
                  </Button>,
                  <Button type="text" danger icon={<Trash2 size={16} />} key="delete"
                    onClick={() => handleDelete(video.id)}>
                    {t('delete')}
                  </Button>,
                ]}
              >
                <Card.Meta
                  title={video.fileName}
                  description={
                    <Space direction="vertical" size="small" style={{ width: '100%' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                        <span>{t('duration')}:</span>
                        <Tag>{formatDuration(video.duration)}</Tag>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                        <span>{t('resolution')}:</span>
                        <Tag>{video.resolution}</Tag>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                        <span>{t('fileSize')}:</span>
                        <Tag>{formatFileSize(video.fileSize)}</Tag>
                      </div>
                      <div style={{ fontSize: 12, color: '#999', marginTop: 8 }}>
                        {t('uploadTime')}: {video.uploadTime}
                      </div>
                    </Space>
                  }
                />
              </Card>
            </Col>
          ))}
        </Row>
      )}

      <Modal
        title="注册本地视频文件"
        open={registerModalOpen}
        onOk={handleRegister}
        onCancel={() => setRegisterModalOpen(false)}
        okText="注册"
      >
        <p>输入视频文件的完整路径：</p>
        <Input
          value={registerPath}
          onChange={e => setRegisterPath(e.target.value)}
          placeholder="例如: C:\Users\huang\Videos\14.mp4"
        />
      </Modal>
    </div>
  );
}
