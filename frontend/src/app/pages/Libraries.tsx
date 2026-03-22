import { useState, useEffect } from 'react';
import { Card, Row, Col, Button, Avatar, Space, Modal, Input, message } from 'antd';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { FolderPlus, Users } from 'lucide-react';
import { getLibraries, createLibrary } from '../api';
import type { CharacterLibrary } from '../types';

export function Libraries() {
  const { t } = useTranslation();
  const [libraries, setLibraries] = useState<CharacterLibrary[]>([]);
  const [modalOpen, setModalOpen] = useState(false);
  const [newName, setNewName] = useState('');

  const loadLibraries = async () => {
    const data = await getLibraries();
    setLibraries(data);
  };

  useEffect(() => { loadLibraries(); }, []);

  const handleCreate = async () => {
    if (!newName.trim()) return;
    await createLibrary(newName.trim());
    message.success('人物库创建成功');
    setModalOpen(false);
    setNewName('');
    loadLibraries();
  };

  return (
    <div>
      <div style={{ marginBottom: 24 }}>
        <Button type="primary" icon={<FolderPlus size={16} />} onClick={() => setModalOpen(true)}>
          {t('createNewLibrary')}
        </Button>
      </div>

      <Row gutter={[16, 16]}>
        {libraries.map((library) => (
          <Col xs={24} sm={12} lg={8} key={library.id}>
            <Link to={`/libraries/${library.id}`}>
              <Card hoverable>
                <div style={{ marginBottom: 16 }}>
                  <div style={{ fontSize: 18, fontWeight: 600, marginBottom: 8 }}>
                    {library.name}
                  </div>
                  <div style={{ color: '#666', fontSize: 12 }}>
                    {t('createdTime')}: {library.createdTime}
                  </div>
                </div>

                <div style={{ 
                  display: 'flex', 
                  alignItems: 'center', 
                  justifyContent: 'space-between',
                  marginBottom: 16
                }}>
                  <Space>
                    <Users size={16} />
                    <span>{library.characters.length} {t('charactersCount')}</span>
                  </Space>
                </div>

                <Avatar.Group maxCount={4}>
                  {library.characters.slice(0, 4).map((char) => (
                    <Avatar
                      key={char.id}
                      style={{ backgroundColor: char.color }}
                      src={char.photos[0]}
                    >
                      {char.name}
                    </Avatar>
                  ))}
                </Avatar.Group>
              </Card>
            </Link>
          </Col>
        ))}
      </Row>
      <Modal title="新建人物库" open={modalOpen} onOk={handleCreate} onCancel={() => setModalOpen(false)} okText="创建">
        <Input value={newName} onChange={e => setNewName(e.target.value)} placeholder="请输入人物库名称" />
      </Modal>
    </div>
  );
}
