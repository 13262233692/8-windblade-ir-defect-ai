import { Layout, Menu, theme } from 'antd'
import { Outlet, useNavigate, useLocation } from 'react-router-dom'
import {
  DashboardOutlined,
  FileImageOutlined,
  CheckCircleOutlined,
  SearchOutlined,
  ThunderboltOutlined,
  CameraOutlined,
} from '@ant-design/icons'

const { Header, Sider, Content } = Layout

export default function MainLayout() {
  const navigate = useNavigate()
  const location = useLocation()
  const { token: { colorBgContainer, borderRadiusLG } } = theme.useToken()

  const menuItems = [
    { key: '/', icon: <DashboardOutlined />, label: '数据概览' },
    { key: '/batches', icon: <FileImageOutlined />, label: '巡检批次' },
    { key: '/review', icon: <CheckCircleOutlined />, label: '人工复核' },
    { key: '/query', icon: <SearchOutlined />, label: '缺陷查询' },
    { key: '/reshoot-tasks', icon: <CameraOutlined />, label: '复拍任务' },
  ]

  const selectedKey = menuItems.find(
    item => location.pathname === item.key || location.pathname.startsWith(item.key + '/')
  )?.key || '/'

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Sider trigger={null} collapsible collapsed={false}>
        <div style={{
          height: 64,
          margin: 16,
          background: 'linear-gradient(135deg, #1890ff 0%, #096dd9 100%)',
          borderRadius: 8,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          color: '#fff',
          fontWeight: 600,
          fontSize: 14,
          padding: '0 12px',
          textAlign: 'center',
        }}>
          <ThunderboltOutlined style={{ marginRight: 8, fontSize: 20 }} />
          风场叶片巡检
        </div>
        <Menu
          theme="dark"
          mode="inline"
          selectedKeys={[selectedKey]}
          items={menuItems}
          onClick={({ key }) => navigate(key)}
        />
      </Sider>
      <Layout>
        <Header style={{
          padding: '0 24px',
          background: colorBgContainer,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          borderBottom: '1px solid #f0f0f0',
        }}>
          <div style={{ fontSize: 18, fontWeight: 600 }}>
            海上风电场风机叶片红外巡检缺陷标注平台
          </div>
          <div style={{ color: '#666', fontSize: 13 }}>
            {new Date().toLocaleDateString('zh-CN', { year: 'numeric', month: 'long', day: 'numeric', weekday: 'long' })}
          </div>
        </Header>
        <Content style={{
          margin: 24,
          padding: 24,
          background: colorBgContainer,
          borderRadius: borderRadiusLG,
          minHeight: 280,
        }}>
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  )
}
