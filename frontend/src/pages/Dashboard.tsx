import { useEffect } from 'react'
import { Card, Row, Col, Statistic, Progress, Table, Tag } from 'antd'
import {
  FileImageOutlined,
  SafetyCertificateOutlined,
  CheckCircleTwoTone,
  ExclamationCircleTwoTone,
  CloseCircleTwoTone,
  ThunderboltOutlined,
  DashboardOutlined,
} from '@ant-design/icons'
import { useAppStore } from '../hooks/store'
import { apiClient } from '../api/client'
import { DEFECT_STATUS_COLORS, DEFECT_STATUS_LABELS, DEFECT_TYPE_LABELS, DEFECT_TYPE_COLORS } from '../types'
import type { DefectStatus, DefectType } from '../types'

export default function Dashboard() {
  const { stats, setStats, loading, setLoading } = useAppStore()

  useEffect(() => {
    const load = async () => {
      setLoading('stats', true)
      try {
        const data = await apiClient.getOverviewStats()
        setStats(data)
      } finally {
        setLoading('stats', false)
      }
    }
    load()
    const interval = setInterval(load, 30000)
    return () => clearInterval(interval)
  }, [])

  const statusEntries: [DefectStatus, number][] = stats ? (
    (Object.entries(stats.reviews.by_status) as [DefectStatus, number][])
  ) : []

  const typeEntries: [DefectType, number][] = stats ? (
    (Object.entries(stats.detections.by_type) as [DefectType, number][])
  ) : []

  const processProgress = stats?.images.total
    ? Math.round((stats.images.completed / stats.images.total) * 100)
    : 0

  return (
    <div>
      <Row gutter={[16, 16]}>
        <Col xs={24} sm={12} md={6}>
          <Card loading={loading.stats}>
            <Statistic
              title="风机数量"
              value={stats?.turbines || 0}
              prefix={<DashboardOutlined style={{ color: '#1890ff' }} />}
              valueStyle={{ color: '#1890ff' }}
            />
          </Card>
        </Col>
        <Col xs={24} sm={12} md={6}>
          <Card loading={loading.stats}>
            <Statistic
              title="巡检批次"
              value={stats?.batches || 0}
              prefix={<SafetyCertificateOutlined style={{ color: '#52c41a' }} />}
              valueStyle={{ color: '#52c41a' }}
            />
          </Card>
        </Col>
        <Col xs={24} sm={12} md={6}>
          <Card loading={loading.stats}>
            <Statistic
              title="图片总数"
              value={stats?.images.total || 0}
              prefix={<FileImageOutlined style={{ color: '#722ed1' }} />}
              valueStyle={{ color: '#722ed1' }}
              suffix={
                <span style={{ fontSize: 14, color: '#8c8c8c', marginLeft: 8 }}>
                  已处理 {stats?.images.completed || 0}
                </span>
              }
            />
          </Card>
        </Col>
        <Col xs={24} sm={12} md={6}>
          <Card loading={loading.stats}>
            <Statistic
              title="缺陷检测数"
              value={stats?.detections.total || 0}
              prefix={<ThunderboltOutlined style={{ color: '#fa8c16' }} />}
              valueStyle={{ color: '#fa8c16' }}
              suffix={
                <span style={{ fontSize: 14, color: '#8c8c8c', marginLeft: 8 }}>
                  置信度 {((stats?.detections.avg_confidence || 0) * 100).toFixed(1)}%
                </span>
              }
            />
          </Card>
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} md={10}>
          <Card title="推理处理进度" loading={loading.stats}>
            <div style={{ marginBottom: 16 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 8 }}>
                <span>总体进度</span>
                <span style={{ color: processProgress === 100 ? '#52c41a' : '#1890ff' }}>
                  {stats?.images.completed || 0} / {stats?.images.total || 0} ({processProgress}%)
                </span>
              </div>
              <Progress percent={processProgress} />
            </div>
            <Row gutter={8}>
              <Col span={8}>
                <div style={{ textAlign: 'center', padding: 12, background: '#f6ffed', borderRadius: 6 }}>
                  <CheckCircleTwoTone twoToneColor="#52c41a" style={{ fontSize: 24 }} />
                  <div style={{ fontSize: 20, fontWeight: 600, color: '#52c41a', marginTop: 4 }}>
                    {stats?.images.completed || 0}
                  </div>
                  <div style={{ fontSize: 12, color: '#666' }}>已完成</div>
                </div>
              </Col>
              <Col span={8}>
                <div style={{ textAlign: 'center', padding: 12, background: '#fff7e6', borderRadius: 6 }}>
                  <ExclamationCircleTwoTone twoToneColor="#fa8c16" style={{ fontSize: 24 }} />
                  <div style={{ fontSize: 20, fontWeight: 600, color: '#fa8c16', marginTop: 4 }}>
                    {stats?.images.pending || 0}
                  </div>
                  <div style={{ fontSize: 12, color: '#666' }}>待处理</div>
                </div>
              </Col>
              <Col span={8}>
                <div style={{ textAlign: 'center', padding: 12, background: '#fff1f0', borderRadius: 6 }}>
                  <CloseCircleTwoTone twoToneColor="#f5222d" style={{ fontSize: 24 }} />
                  <div style={{ fontSize: 20, fontWeight: 600, color: '#f5222d', marginTop: 4 }}>
                    {stats?.images.failed || 0}
                  </div>
                  <div style={{ fontSize: 12, color: '#666' }}>失败</div>
                </div>
              </Col>
            </Row>
          </Card>
        </Col>

        <Col xs={24} md={7}>
          <Card title="缺陷类型分布" loading={loading.stats}>
            {typeEntries.map(([type, count]) => (
              <div key={type} style={{ marginBottom: 16 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
                  <Tag color={DEFECT_TYPE_COLORS[type]}>
                    {DEFECT_TYPE_LABELS[type]}
                  </Tag>
                  <span style={{ fontWeight: 500 }}>{count}</span>
                </div>
                <Progress
                  percent={stats?.detections.total ? Math.round((count / stats.detections.total) * 100) : 0}
                  showInfo={false}
                  strokeColor={DEFECT_TYPE_COLORS[type]}
                  size="small"
                />
              </div>
            ))}
          </Card>
        </Col>

        <Col xs={24} md={7}>
          <Card title="复核状态统计" loading={loading.stats}>
            {statusEntries.map(([status, count]) => {
              const total = stats?.reviews.total || 1
              return (
                <div key={status} style={{ marginBottom: 16 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
                    <Tag color={DEFECT_STATUS_COLORS[status]}>
                      {DEFECT_STATUS_LABELS[status]}
                    </Tag>
                    <span style={{ fontWeight: 500 }}>{count}</span>
                  </div>
                  <Progress
                    percent={Math.round((count / total) * 100)}
                    showInfo={false}
                    size="small"
                  />
                </div>
              )
            })}
            <div style={{ textAlign: 'center', marginTop: 8, padding: 12, background: '#fafafa', borderRadius: 6 }}>
              <div style={{ fontSize: 24, fontWeight: 600, color: '#1890ff' }}>
                {stats?.reviews.total || 0}
              </div>
              <div style={{ fontSize: 12, color: '#666' }}>已复核总数</div>
            </div>
          </Card>
        </Col>
      </Row>
    </div>
  )
}
