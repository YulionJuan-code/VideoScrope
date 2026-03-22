import { Card, Form, Select, Switch, Slider, InputNumber, Button, Input, message, Divider, Tag, Space, Table, Modal, Popconfirm } from 'antd';
import { useTranslation } from 'react-i18next';
import { useState, useEffect } from 'react';
import { Plus, Trash2, CheckCircle, AlertCircle } from 'lucide-react';

const API_BASE = 'http://localhost:8000/api';

interface LLMProvider {
  id: string;
  name: string;
  provider: string;
  baseUrl: string;
  apiKey: string;
  model: string;
  isActive: boolean;
  status?: 'connected' | 'error' | 'unknown';
}

const PROVIDER_PRESETS: Record<string, { baseUrl: string; models: string[] }> = {
  moonshot: {
    baseUrl: 'https://api.moonshot.cn/v1',
    models: ['kimi-k2.5', 'moonshot-v1-128k', 'moonshot-v1-32k'],
  },
  openai: {
    baseUrl: 'https://api.openai.com/v1',
    models: ['gpt-4o', 'gpt-4o-mini', 'gpt-4-turbo'],
  },
  anthropic: {
    baseUrl: 'https://api.anthropic.com/v1',
    models: ['claude-sonnet-4-20250514', 'claude-haiku-4-20250414'],
  },
  deepseek: {
    baseUrl: 'https://api.deepseek.com/v1',
    models: ['deepseek-chat', 'deepseek-reasoner'],
  },
  zhipu: {
    baseUrl: 'https://open.bigmodel.cn/api/paas/v4',
    models: ['glm-4v-plus', 'glm-4v'],
  },
  custom: {
    baseUrl: '',
    models: [],
  },
};

export function Settings() {
  const { t, i18n } = useTranslation();
  const [form] = Form.useForm();
  const [isDark, setIsDark] = useState(localStorage.getItem('theme') === 'dark');

  // LLM providers
  const [providers, setProviders] = useState<LLMProvider[]>([]);
  const [addModalOpen, setAddModalOpen] = useState(false);
  const [addForm] = Form.useForm();
  const [selectedPreset, setSelectedPreset] = useState('moonshot');
  const [testing, setTesting] = useState<string | null>(null);

  // Load providers from backend
  useEffect(() => {
    fetch(`${API_BASE}/llm/providers`).then(r => r.json()).then(setProviders).catch(() => {});
  }, []);

  const handleLanguageChange = (value: string) => {
    i18n.changeLanguage(value);
    localStorage.setItem('language', value);
    message.success('语言设置已更新');
  };

  const handleThemeChange = (checked: boolean) => {
    setIsDark(checked);
    localStorage.setItem('theme', checked ? 'dark' : 'light');
    message.success('主题设置已更新，请刷新页面查看效果');
  };

  const handleSave = async () => {
    try {
      const values = await form.validateFields();
      await fetch(`${API_BASE}/settings`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          frameInterval: values.samplingInterval,
          confidenceThreshold: values.detectionConfidence,
          llmTimeout: values.llmTimeout,
        }),
      });
      message.success('设置已保存');
    } catch {
      message.error('保存失败');
    }
  };

  // ── LLM Provider CRUD ──
  const handleAddProvider = async () => {
    try {
      const values = await addForm.validateFields();
      const res = await fetch(`${API_BASE}/llm/providers`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(values),
      });
      if (!res.ok) throw new Error(await res.text());
      const newProvider = await res.json();
      setProviders(prev => [...prev, newProvider]);
      message.success('模型配置添加成功');
      setAddModalOpen(false);
      addForm.resetFields();
    } catch (err: any) {
      message.error(err.message || '添加失败');
    }
  };

  const handleDeleteProvider = async (id: string) => {
    try {
      await fetch(`${API_BASE}/llm/providers/${id}`, { method: 'DELETE' });
      setProviders(prev => prev.filter(p => p.id !== id));
      message.success('已删除');
    } catch {
      message.error('删除失败');
    }
  };

  const handleSetActive = async (id: string) => {
    try {
      const res = await fetch(`${API_BASE}/llm/providers/${id}/activate`, { method: 'PUT' });
      if (!res.ok) throw new Error(await res.text());
      setProviders(prev => prev.map(p => ({ ...p, isActive: p.id === id })));
      message.success('已切换为当前使用模型');
    } catch (err: any) {
      message.error(err.message);
    }
  };

  const handleTestProvider = async (id: string) => {
    setTesting(id);
    try {
      const res = await fetch(`${API_BASE}/llm/providers/${id}/test`, { method: 'POST' });
      const data = await res.json();
      setProviders(prev => prev.map(p =>
        p.id === id ? { ...p, status: data.ok ? 'connected' : 'error' } : p
      ));
      if (data.ok) {
        message.success('连接测试成功');
      } else {
        message.error(`连接失败: ${data.error}`);
      }
    } catch {
      message.error('测试请求失败');
    } finally {
      setTesting(null);
    }
  };

  const handlePresetChange = (preset: string) => {
    setSelectedPreset(preset);
    const config = PROVIDER_PRESETS[preset];
    if (config) {
      addForm.setFieldsValue({
        provider: preset,
        baseUrl: config.baseUrl,
        model: config.models[0] || '',
      });
    }
  };

  const providerColumns = [
    {
      title: '状态',
      key: 'status',
      width: 70,
      render: (_: any, record: LLMProvider) => (
        <Space>
          {record.isActive && <Tag color="blue">当前</Tag>}
          {record.status === 'connected' && <CheckCircle size={16} color="#52c41a" />}
          {record.status === 'error' && <AlertCircle size={16} color="#ff4d4f" />}
        </Space>
      ),
    },
    {
      title: '名称',
      dataIndex: 'name',
      key: 'name',
      render: (name: string, record: LLMProvider) => (
        <div>
          <div style={{ fontWeight: 500 }}>{name}</div>
          <div style={{ fontSize: 12, color: '#999' }}>{record.provider}</div>
        </div>
      ),
    },
    {
      title: '模型',
      dataIndex: 'model',
      key: 'model',
      render: (model: string) => <Tag>{model}</Tag>,
    },
    {
      title: 'API 地址',
      dataIndex: 'baseUrl',
      key: 'baseUrl',
      ellipsis: true,
      render: (url: string) => <span style={{ fontSize: 12, color: '#666' }}>{url}</span>,
    },
    {
      title: '操作',
      key: 'actions',
      width: 240,
      render: (_: any, record: LLMProvider) => (
        <Space>
          <Button size="small" loading={testing === record.id} onClick={() => handleTestProvider(record.id)}>
            测试
          </Button>
          {!record.isActive && (
            <Button size="small" type="primary" onClick={() => handleSetActive(record.id)}>
              启用
            </Button>
          )}
          <Popconfirm title="确认删除？" onConfirm={() => handleDeleteProvider(record.id)}>
            <Button size="small" danger icon={<Trash2 size={14} />} />
          </Popconfirm>
        </Space>
      ),
    },
  ];

  return (
    <div style={{ maxWidth: 900 }}>
      {/* LLM Model Management */}
      <Card
        title="多模态模型管理"
        extra={
          <Button type="primary" icon={<Plus size={14} />} onClick={() => { setAddModalOpen(true); handlePresetChange('moonshot'); }}>
            添加模型
          </Button>
        }
        style={{ marginBottom: 24 }}
      >
        <div style={{ marginBottom: 16, color: '#666' }}>
          配置用于人物识别验证的多模态大模型 API。系统将使用当前启用的模型进行 LLM 辅助识别。
        </div>
        <Table
          columns={providerColumns}
          dataSource={providers}
          rowKey="id"
          pagination={false}
          locale={{ emptyText: '暂未配置模型，请点击"添加模型"开始配置' }}
          size="middle"
        />
      </Card>

      {/* General Settings */}
      <Card title={t('systemSettings')}>
        <Form
          form={form}
          layout="vertical"
          initialValues={{
            language: i18n.language,
            theme: isDark,
            samplingInterval: 5,
            detectionConfidence: 0.4,
            llmTimeout: 120,
          }}
        >
          <Form.Item label={t('language')} name="language">
            <Select onChange={handleLanguageChange}>
              <Select.Option value="zh">{t('chinese')}</Select.Option>
              <Select.Option value="en">{t('english')}</Select.Option>
            </Select>
          </Form.Item>

          <Form.Item label={t('theme')} name="theme" valuePropName="checked">
            <Switch
              checkedChildren={t('dark')}
              unCheckedChildren={t('light')}
              onChange={handleThemeChange}
            />
          </Form.Item>

          <Divider />

          <Form.Item
            label={t('samplingInterval')}
            name="samplingInterval"
            extra="每 N 帧采样一次进行分析"
          >
            <InputNumber min={1} max={30} style={{ width: '100%' }} />
          </Form.Item>

          <Form.Item
            label={t('detectionConfidence')}
            name="detectionConfidence"
            extra="人脸检测置信度阈值 (0.1 - 0.9)"
          >
            <Slider min={0.1} max={0.9} step={0.1} marks={{ 0.1: '0.1', 0.5: '0.5', 0.9: '0.9' }} />
          </Form.Item>

          <Form.Item
            label={t('llmTimeout') + ' (秒)'}
            name="llmTimeout"
            extra="LLM 验证的最大等待时间"
          >
            <InputNumber min={30} max={300} style={{ width: '100%' }} />
          </Form.Item>

          <Form.Item>
            <Button type="primary" onClick={handleSave}>
              {t('save')}
            </Button>
          </Form.Item>
        </Form>
      </Card>

      {/* Add Provider Modal */}
      <Modal
        title="添加多模态模型"
        open={addModalOpen}
        onOk={handleAddProvider}
        onCancel={() => { setAddModalOpen(false); addForm.resetFields(); }}
        okText="添加"
        width={560}
      >
        <Form form={addForm} layout="vertical">
          <Form.Item label="服务商" name="provider" rules={[{ required: true }]}>
            <Select onChange={handlePresetChange}>
              <Select.Option value="moonshot">Moonshot (Kimi)</Select.Option>
              <Select.Option value="openai">OpenAI</Select.Option>
              <Select.Option value="anthropic">Anthropic (Claude)</Select.Option>
              <Select.Option value="deepseek">DeepSeek</Select.Option>
              <Select.Option value="zhipu">智谱 (GLM)</Select.Option>
              <Select.Option value="custom">自定义</Select.Option>
            </Select>
          </Form.Item>

          <Form.Item label="配置名称" name="name" rules={[{ required: true, message: '请输入名称' }]}>
            <Input placeholder="例如：我的 Kimi 账号" />
          </Form.Item>

          <Form.Item label="API Base URL" name="baseUrl" rules={[{ required: true }]}>
            <Input placeholder="https://api.example.com/v1" />
          </Form.Item>

          <Form.Item label="API Key" name="apiKey" rules={[{ required: true, message: '请输入 API Key' }]}>
            <Input.Password placeholder="sk-..." />
          </Form.Item>

          <Form.Item label="模型名称" name="model" rules={[{ required: true }]}>
            {PROVIDER_PRESETS[selectedPreset]?.models.length > 0 ? (
              <Select>
                {PROVIDER_PRESETS[selectedPreset].models.map(m => (
                  <Select.Option key={m} value={m}>{m}</Select.Option>
                ))}
              </Select>
            ) : (
              <Input placeholder="模型ID" />
            )}
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
