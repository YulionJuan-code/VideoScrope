import { useState, useEffect, useRef } from 'react';
import { Card, Row, Col, Button, Avatar, Space, Tag, Spin, Modal, Input, message, Popconfirm } from 'antd';
import { useTranslation } from 'react-i18next';
import { useParams, Link } from 'react-router';
import { ArrowLeft, UserPlus, Upload, Edit, Trash2, RefreshCw } from 'lucide-react';
import { getLibrary } from '../api';
import type { CharacterLibrary, Character } from '../types';

const API_BASE = 'http://localhost:8000/api';

export function LibraryDetail() {
  const { t } = useTranslation();
  const { id } = useParams();
  const [library, setLibrary] = useState<CharacterLibrary | null>(null);
  const [loading, setLoading] = useState(true);

  // Add character modal
  const [addModalOpen, setAddModalOpen] = useState(false);
  const [newCharName, setNewCharName] = useState('');
  const addPhotoRef = useRef<HTMLInputElement>(null);
  const [addPhotoFile, setAddPhotoFile] = useState<File | null>(null);

  // Edit name modal
  const [editModalOpen, setEditModalOpen] = useState(false);
  const [editCharId, setEditCharId] = useState('');
  const [editCharName, setEditCharName] = useState('');

  // Upload photo
  const uploadPhotoRef = useRef<HTMLInputElement>(null);
  const [uploadCharId, setUploadCharId] = useState('');

  // Avatar modal (click avatar to upload/replace)
  const [avatarModalOpen, setAvatarModalOpen] = useState(false);
  const [avatarChar, setAvatarChar] = useState<Character | null>(null);
  const avatarUploadRef = useRef<HTMLInputElement>(null);
  const [avatarUploading, setAvatarUploading] = useState(false);

  const loadLibrary = () => {
    if (!id) return;
    getLibrary(id).then(setLibrary).finally(() => setLoading(false));
  };

  useEffect(() => { loadLibrary(); }, [id]);

  // ── Add Character ──
  const handleAddCharacter = async () => {
    if (!newCharName.trim() || !id) return;
    const form = new FormData();
    form.append('name', newCharName.trim());
    if (addPhotoFile) {
      form.append('photo', addPhotoFile);
    }
    try {
      const res = await fetch(`${API_BASE}/libraries/${id}/characters`, { method: 'POST', body: form });
      if (!res.ok) throw new Error(await res.text());
      message.success('角色添加成功');
      setAddModalOpen(false);
      setNewCharName('');
      setAddPhotoFile(null);
      loadLibrary();
    } catch (err: any) {
      message.error(err.message);
    }
  };

  // ── Edit Character Name ──
  const handleEditName = async () => {
    if (!editCharName.trim() || !id) return;
    try {
      const res = await fetch(`${API_BASE}/libraries/${id}/characters/${editCharId}/name`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: editCharName.trim() }),
      });
      if (!res.ok) throw new Error(await res.text());
      message.success('名称已更新');
      setEditModalOpen(false);
      loadLibrary();
    } catch (err: any) {
      message.error(err.message);
    }
  };

  // ── Upload Photo ──
  const handleUploadPhoto = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !id || !uploadCharId) return;
    const form = new FormData();
    form.append('photo', file);
    try {
      const res = await fetch(`${API_BASE}/libraries/${id}/characters/${uploadCharId}/photos`, {
        method: 'POST', body: form,
      });
      if (!res.ok) throw new Error(await res.text());
      message.success('照片上传成功');
      loadLibrary();
    } catch (err: any) {
      message.error(err.message);
    }
    e.target.value = '';
  };

  // ── Avatar Upload/Replace ──
  const handleAvatarUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !id || !avatarChar) return;
    setAvatarUploading(true);
    const form = new FormData();
    form.append('avatar', file);
    try {
      const res = await fetch(`${API_BASE}/libraries/${id}/characters/${avatarChar.id}/avatar`, {
        method: 'PUT', body: form,
      });
      if (!res.ok) throw new Error(await res.text());
      const data = await res.json();
      // Update avatarChar state immediately for preview
      setAvatarChar(prev => prev ? { ...prev, avatar: data.avatar } : null);
      message.success('头像已更新');
      loadLibrary();
    } catch (err: any) {
      message.error(err.message);
    } finally {
      setAvatarUploading(false);
    }
    e.target.value = '';
  };

  // ── Delete Character ──
  const handleDelete = async (charId: string) => {
    if (!id) return;
    try {
      const res = await fetch(`${API_BASE}/libraries/${id}/characters/${charId}`, { method: 'DELETE' });
      if (!res.ok) throw new Error(await res.text());
      message.success('角色已删除');
      loadLibrary();
    } catch (err: any) {
      message.error(err.message);
    }
  };

  if (loading) return <Spin size="large" style={{ display: 'block', margin: '100px auto' }} />;
  if (!library) return <Card>Library not found</Card>;

  return (
    <div>
      <div style={{ marginBottom: 24 }}>
        <Space>
          <Link to="/libraries">
            <Button icon={<ArrowLeft size={16} />}>返回</Button>
          </Link>
        </Space>
      </div>

      <Card style={{ marginBottom: 24 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div>
            <div style={{ fontSize: 24, fontWeight: 600, marginBottom: 8 }}>
              {library.name}
            </div>
            <div style={{ color: '#666' }}>
              {library.characters.length} 个角色 · 创建于 {library.createdTime}
            </div>
          </div>
          <Button type="primary" icon={<UserPlus size={16} />} onClick={() => setAddModalOpen(true)}>
            {t('addCharacter')}
          </Button>
        </div>
      </Card>

      <Row gutter={[16, 16]}>
        {library.characters.map((character) => (
          <Col xs={24} sm={12} lg={8} key={character.id}>
            <Card
              hoverable
              actions={[
                <Button type="text" icon={<Upload size={16} />} key="upload"
                  onClick={() => { setUploadCharId(character.id); uploadPhotoRef.current?.click(); }}>
                  {t('uploadPhoto')}
                </Button>,
                <Button type="text" icon={<Edit size={16} />} key="edit"
                  onClick={() => { setEditCharId(character.id); setEditCharName(character.name); setEditModalOpen(true); }}>
                  {t('editName')}
                </Button>,
                <Popconfirm title="确认删除该角色？" onConfirm={() => handleDelete(character.id)} key="delete">
                  <Button type="text" danger icon={<Trash2 size={16} />}>
                    {t('delete')}
                  </Button>
                </Popconfirm>,
              ]}
            >
              <div
                style={{ textAlign: 'center', marginBottom: 16, cursor: 'pointer', position: 'relative' }}
                onClick={() => { setAvatarChar(character); setAvatarModalOpen(true); }}
              >
                <div style={{ position: 'relative', display: 'inline-block' }}>
                  <Avatar
                    size={120}
                    style={{ backgroundColor: character.color }}
                    src={character.avatar ? `${API_BASE.replace('/api', '')}${character.avatar}` : undefined}
                  >
                    {character.name}
                  </Avatar>
                  <div style={{
                    position: 'absolute', bottom: 0, right: 0,
                    width: 32, height: 32, borderRadius: '50%',
                    backgroundColor: '#1677FF', display: 'flex',
                    alignItems: 'center', justifyContent: 'center',
                    border: '2px solid #fff', boxShadow: '0 2px 4px rgba(0,0,0,0.2)'
                  }}>
                    <Upload size={14} color="#fff" />
                  </div>
                </div>
              </div>
              <div style={{ textAlign: 'center' }}>
                <div style={{ fontSize: 18, fontWeight: 600, marginBottom: 8 }}>
                  {character.name}
                </div>
                <Tag color={character.color}>ID: {character.id}</Tag>
                <div style={{ marginTop: 8, color: '#666', fontSize: 12 }}>
                  {character.photos.length} 张参考照片
                </div>
              </div>
            </Card>
          </Col>
        ))}
      </Row>

      {/* Hidden file input for uploading photos */}
      <input type="file" accept="image/*" ref={uploadPhotoRef} style={{ display: 'none' }} onChange={handleUploadPhoto} />

      {/* Add Character Modal */}
      <Modal title="添加角色" open={addModalOpen} onOk={handleAddCharacter} onCancel={() => { setAddModalOpen(false); setAddPhotoFile(null); }} okText="添加">
        <div style={{ marginBottom: 16 }}>
          <div style={{ marginBottom: 8 }}>角色名称：</div>
          <Input value={newCharName} onChange={e => setNewCharName(e.target.value)} placeholder="例如：女主、男1" />
        </div>
        <div>
          <div style={{ marginBottom: 8 }}>参考照片（可选）：</div>
          <input type="file" accept="image/*" ref={addPhotoRef} onChange={e => setAddPhotoFile(e.target.files?.[0] || null)} />
          {addPhotoFile && <div style={{ marginTop: 4, color: '#52c41a' }}>已选择: {addPhotoFile.name}</div>}
        </div>
      </Modal>

      {/* Edit Name Modal */}
      <Modal title="编辑角色名称" open={editModalOpen} onOk={handleEditName} onCancel={() => setEditModalOpen(false)} okText="保存">
        <Input value={editCharName} onChange={e => setEditCharName(e.target.value)} />
      </Modal>

      {/* Avatar Modal — upload/replace avatar */}
      <Modal
        title={avatarChar ? `${avatarChar.name} — 头像管理` : '头像管理'}
        open={avatarModalOpen}
        onCancel={() => setAvatarModalOpen(false)}
        footer={[
          <Button key="close" onClick={() => setAvatarModalOpen(false)}>关闭</Button>,
        ]}
        width={420}
      >
        {avatarChar && (
          <div>
            {/* Current avatar large preview */}
            <div style={{ textAlign: 'center', marginBottom: 24 }}>
              <Avatar
                size={180}
                style={{ backgroundColor: avatarChar.color }}
                src={avatarChar.avatar ? `${API_BASE.replace('/api', '')}${avatarChar.avatar}` : undefined}
              >
                {avatarChar.name}
              </Avatar>
              <div style={{ marginTop: 12, fontSize: 16, fontWeight: 600 }}>{avatarChar.name}</div>
            </div>

            {/* Upload / Replace buttons */}
            <div style={{ textAlign: 'center' }}>
              {avatarChar.avatar ? (
                <Space direction="vertical" size={12}>
                  <Button
                    type="primary"
                    icon={<RefreshCw size={14} />}
                    loading={avatarUploading}
                    onClick={() => avatarUploadRef.current?.click()}
                  >
                    更换头像
                  </Button>
                  <div style={{ color: '#999', fontSize: 12 }}>点击上方按钮选择新图片直接替换当前头像</div>
                </Space>
              ) : (
                <Space direction="vertical" size={12}>
                  <Button
                    type="primary"
                    icon={<Upload size={14} />}
                    loading={avatarUploading}
                    onClick={() => avatarUploadRef.current?.click()}
                  >
                    上传头像
                  </Button>
                  <div style={{ color: '#999', fontSize: 12 }}>暂无头像，请上传一张图片作为角色头像</div>
                </Space>
              )}
            </div>
          </div>
        )}
        <input type="file" accept="image/*" ref={avatarUploadRef} style={{ display: 'none' }} onChange={handleAvatarUpload} />
      </Modal>
    </div>
  );
}
