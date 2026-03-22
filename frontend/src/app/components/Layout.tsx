import { useState } from 'react';
import { Outlet, Link, useLocation } from 'react-router';
import { Layout as AntLayout, Menu, ConfigProvider, theme } from 'antd';
import { useTranslation } from 'react-i18next';
import { 
  LayoutDashboard, 
  Video, 
  Users, 
  ListChecks, 
  BarChart3, 
  Settings as SettingsIcon,
  Film
} from 'lucide-react';

const { Header, Sider, Content } = AntLayout;

export function Layout() {
  const { t } = useTranslation();
  const location = useLocation();
  const [collapsed, setCollapsed] = useState(false);
  const [isDark, setIsDark] = useState(() => {
    return localStorage.getItem('theme') === 'dark';
  });

  const menuItems = [
    { key: '/', icon: <LayoutDashboard size={20} />, label: t('dashboard') },
    { key: '/videos', icon: <Video size={20} />, label: t('videos') },
    { key: '/libraries', icon: <Users size={20} />, label: t('libraries') },
    { key: '/tasks', icon: <ListChecks size={20} />, label: t('tasks') },
    { key: '/settings', icon: <SettingsIcon size={20} />, label: t('settings') },
  ];

  const currentPath = '/' + location.pathname.split('/')[1] || '/';
  const selectedKey = currentPath === '/' ? '/' : currentPath;

  return (
    <ConfigProvider
      theme={{
        algorithm: isDark ? theme.darkAlgorithm : theme.defaultAlgorithm,
        token: {
          colorPrimary: '#1677FF',
        },
      }}
    >
      <AntLayout style={{ minHeight: '100vh' }}>
        <Sider 
          collapsible 
          collapsed={collapsed} 
          onCollapse={setCollapsed}
          style={{
            overflow: 'auto',
            height: '100vh',
            position: 'fixed',
            left: 0,
            top: 0,
            bottom: 0,
          }}
        >
          <div style={{ 
            height: 64, 
            display: 'flex', 
            alignItems: 'center', 
            justifyContent: 'center',
            padding: '16px',
            color: '#fff',
            fontSize: collapsed ? '16px' : '18px',
            fontWeight: 600,
          }}>
            <Film size={24} style={{ marginRight: collapsed ? 0 : 8 }} />
            {!collapsed && 'VideoScope'}
          </div>
          <Menu
            theme="dark"
            mode="inline"
            selectedKeys={[selectedKey]}
            items={menuItems.map(item => ({
              ...item,
              label: <Link to={item.key}>{item.label}</Link>
            }))}
          />
        </Sider>
        <AntLayout style={{ marginLeft: collapsed ? 80 : 200, transition: 'margin-left 0.2s' }}>
          <Header style={{ 
            padding: '0 24px', 
            background: isDark ? '#141414' : '#fff',
            borderBottom: `1px solid ${isDark ? '#424242' : '#f0f0f0'}`,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between'
          }}>
            <div style={{ fontSize: '20px', fontWeight: 600 }}>
              {menuItems.find(item => item.key === selectedKey)?.label || 'VideoScope'}
            </div>
          </Header>
          <Content style={{ 
            margin: '24px',
            overflow: 'initial',
          }}>
            <Outlet />
          </Content>
        </AntLayout>
      </AntLayout>
    </ConfigProvider>
  );
}
