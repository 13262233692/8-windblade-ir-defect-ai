import { useEffect, useState } from 'react'
import {
  Card, Table, Button, Space, Tag, Select, Input, Slider, Image,
  Row, Col, Statistic, Progress, Empty, Modal, Descriptions, Tooltip, Popover, List
} from 'antd'
import {
  SearchOutlined, EyeOutlined, FilterOutlined, DownloadOutlined,
  BarChartOutlined, DashboardOutlined, FileImageOutlined
} from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import { apiClient } from '../api/client'
import type { ReviewLabel, DefectStatus, DefectType, PaginatedResponse, OverviewStats } from '../types'
import {
  DEFECT_TYPE_LABELS, DEFECT_TYPE_COLORS,
  DEFECT_STATUS_LABELS, DEFECT_STATUS_COLORS
} from '../types'

const { Option } = Select

interface QueryResult extends ReviewLabel {
  image?: { id: number; thumbnail_path?: string; original_filename: string }
  blade?: { blade_number: string }
  turbine?: { turbine_code: string; farm_name: string }
  detection?: {
    confidence: number
    max_temperature?: number
    min_temperature?: number
    avg_temperature?: number
    model_version?: string
  }
}

export default function DefectQuery() {
  const navigate = useNavigate()
  const [loading, setLoading] = useState(false)
  const [data, setData] = useState<QueryResult[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)

  const [stats, setStats] = useState<OverviewStats | null>(null)

  const [filterTurbine, setFilterTurbine] = useState<string | undefined>()
  const [filterBlade, setFilterBlade] = useState<string | undefined>()
  const [filterDefectType, setFilterDefectType] = useState<DefectType | undefined>()
  const [filterStatus, setFilterStatus] = useState<DefectStatus | undefined>()
  const [filterBatchId, setFilterBatchId] = useState<number | undefined>()
  const [confidenceRange, setConfidenceRange] = useState<[number, number]>([0, 1])

  const [detailModal, setDetailModal] = useState<QueryResult | null>(null)

  const loadStats = async () => {
    try {
      const s = await apiClient.getOverviewStats()
      setStats(s)
    } catch (e) { }
  }

  const loadData = async () => {
    setLoading(true)
    try {
      const result: PaginatedResponse<QueryResult> = await apiClient.queryDefects({
        turbine_code: filterTurbine,
        blade_number: filterBlade,
        defect_type: filterDefectType,
        defect_status: filterStatus,
        batch_id: filterBatchId,
        confidence_min: confidenceRange[0] > 0 ? confidenceRange[0] : undefined,
        confidence_max: confidenceRange[1] < 1 ? confidenceRange[1] : undefined,
        page,
        page_size: pageSize,
      })
      setData(result.items || [])
      setTotal(result.total || 0)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadStats()
  }, [])

  useEffect(() => { loadData() }, [page, pageSize])

  const handleSearch = () => { setPage(1); loadData() }
  const handleReset = () => {
    setFilterTurbine(undefined)
    setFilterBlade(undefined)
    setFilterDefectType(undefined)
    setFilterStatus(undefined)
    setFilterBatchId(undefined)
    setConfidenceRange([0, 1])
    setPage(1)
    setTimeout(loadData, 50)
  }

  const exportCSV = () => {
    const headers = ['风机编号', '叶片编号', '缺陷类型', '置信度(%)', '热异常评分', '复核状态', '复核人', '复核时间']
    const rows = data.map(r => [
      r.turbine?.turbine_code || '',
      r.blade?.blade_number || '',
      DEFECT_TYPE_LABELS[r.defect_type],
      r.detection?.confidence ? (r.detection.confidence * 100).toFixed(1) : '',
      r.thermal_anomaly_score?.toFixed(1) || '',
      DEFECT_STATUS_LABELS[r.defect_status],
      r.reviewer_name || '',
      r.reviewed_at || '',
    ])
    const csv = [headers, ...rows].map(row => row.join(',')).join('\n')
    const blob = new Blob(['\uFEFF' + csv], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `defect_export_${Date.now()}.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  const typeSummary = stats ? (Object.entries(stats.detections.by_type) as [DefectType, number][]) : []
  const statusSummary = stats ? (Object.entries(stats.reviews.by_status) as [DefectStatus, number][]) : []
  const totalDetections = stats?.detections.total || 0
  const totalReviews = stats?.reviews.total || 1

  const columns = [
    {
      title: '缩略图',
      width: 100,
      fixed: 'left' as const,
      render: (_: any, r: QueryResult) => (
        r.image?.id ? (
          <Popover
            content={
              <Image
                src={apiClient.getImageRawUrl(r.image.id)}
                width={400}
                style={{ borderRadius: 4 }}
                preview={false}
              />
            }
            trigger="hover"
          >
            <Image
              width={80}
              height={60}
              src={apiClient.getImageThumbUrl(r.image.id)}
              style={{ objectFit: 'cover', borderRadius: 4, cursor: 'pointer' }}
              preview={{ src: apiClient.getImageRawUrl(r.image.id) }}
            />
          </Popover>
        ) : <div style={{ width: 80, height: 60, background: '#f0f0f0', borderRadius: 4 }} />
      ),
    },
    {
      title: '风机/叶片',
      width: 130,
      render: (_: any, r: QueryResult) => (
        <div>
          <Tag color="blue" style={{ margin: 0 }}>{r.turbine?.turbine_code || '-'}</Tag>
          <div style={{ fontSize: 12, color: '#666', marginTop: 4 }}>
            叶片 {r.blade?.blade_number || '-'}
          </div>
          <div style={{ fontSize: 11, color: '#999' }}>{r.turbine?.farm_name || ''}</div>
        </div>
      ),
    },
    {
      title: '缺陷类型',
      dataIndex: 'defect_type',
      key: 'defect_type',
      width: 110,
      filters: (Object.keys(DEFECT_TYPE_LABELS) as DefectType[]).map(t => ({
        text: DEFECT_TYPE_LABELS[t], value: t
      })),
      onFilter: (value: any, r: QueryResult) => r.defect_type === value,
      render: (t: DefectType) => (
        <Tag color={DEFECT_TYPE_COLORS[t]} style={{ margin: 0 }}>
          {DEFECT_TYPE_LABELS[t]}
        </Tag>
      ),
    },
    {
      title: '置信度',
      key: 'confidence',
      width: 120,
      sorter: (a: QueryResult, b: QueryResult) =>
        (a.detection?.confidence || 0) - (b.detection?.confidence || 0),
      render: (_: any, r: QueryResult) => {
        const c = r.detection?.confidence
        if (c === undefined) return <span style={{ color: '#999' }}>人工标注</span>
        const color = c > 0.85 ? '#52c41a' : c > 0.7 ? '#fa8c16' : '#f5222d'
        return (
          <div>
            <Progress
              percent={Math.round(c * 100)}
              size="small"
              strokeColor={color}
              showInfo={false}
              style={{ width: 70, margin: 0 }}
            />
            <span style={{ fontSize: 12, color, marginLeft: 4 }}>{(c * 100).toFixed(1)}%</span>
          </div>
        )
      },
    },
    {
      title: '热异常评分',
      dataIndex: 'thermal_anomaly_score',
      key: 'thermal',
      width: 100,
      sorter: (a: QueryResult, b: QueryResult) =>
        (a.thermal_anomaly_score || 0) - (b.thermal_anomaly_score || 0),
      render: (s: number) => {
        if (s === undefined || s === null) return '-'
        const color = s > 7 ? '#f5222d' : s > 4 ? '#fa8c16' : '#52c41a'
        return (
          <span style={{ color, fontWeight: 500 }}>
            {s.toFixed(1)}
            <span style={{ color: '#999', fontWeight: 400 }}>/10</span>
          </span>
        )
      },
    },
    {
      title: '温度 (°C)',
      key: 'temp',
      width: 130,
      render: (_: any, r: QueryResult) => r.detection ? (
        <div style={{ fontSize: 12 }}>
          <div>最高: <span style={{ color: '#f5222d' }}>{r.detection.max_temperature?.toFixed(1) || '-'}</span></div>
          <div>平均: <span style={{ color: '#fa8c16' }}>{r.detection.avg_temperature?.toFixed(1) || '-'}</span></div>
          <div>最低: <span style={{ color: '#1890ff' }}>{r.detection.min_temperature?.toFixed(1) || '-'}</span></div>
        </div>
      ) : '-',
    },
    {
      title: '复核状态',
      dataIndex: 'defect_status',
      key: 'status',
      width: 110,
      filters: (Object.keys(DEFECT_STATUS_LABELS) as DefectStatus[]).map(s => ({
        text: DEFECT_STATUS_LABELS[s], value: s
      })),
      onFilter: (value: any, r: QueryResult) => r.defect_status === value,
      render: (s: DefectStatus) => (
        <Tag color={DEFECT_STATUS_COLORS[s]} style={{ margin: 0 }}>
          {DEFECT_STATUS_LABELS[s]}
        </Tag>
      ),
    },
    {
      title: '来源',
      key: 'source',
      width: 90,
      render: (_: any, r: QueryResult) => (
        <Space direction="vertical" size={2}>
          {r.is_manual_annotation && <Tag color="purple" style={{ margin: 0 }}>人工</Tag>}
          {r.overrides_detection && <Tag color="orange" style={{ margin: 0 }}>已覆盖</Tag>}
          {!r.is_manual_annotation && !r.overrides_detection && <Tag style={{ margin: 0 }}>模型</Tag>}
        </Space>
      ),
    },
    {
      title: '复核信息',
      key: 'reviewer',
      width: 130,
      render: (_: any, r: QueryResult) => (
        <div style={{ fontSize: 12 }}>
          <div>{r.reviewer_name || '-'}</div>
          <div style={{ color: '#999' }}>{r.reviewed_at?.slice(0, 16).replace('T', ' ') || '-'}</div>
        </div>
      ),
    },
    {
      title: '操作',
      key: 'action',
      width: 80,
      fixed: 'right' as const,
      render: (_: any, r: QueryResult) => (
        <Tooltip title="在标注工具中查看">
          <Button
            type="link"
            size="small"
            icon={<EyeOutlined />}
            onClick={() => navigate(`/review?imageId=${r.image?.id}`)}
          >
            标注
          </Button>
        </Tooltip>
      ),
    },
  ]

  return (
    <div>
      <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div style={{ fontSize: 20, fontWeight: 600 }}>
          <SearchOutlined style={{ marginRight: 8 }} />
          缺陷综合查询
        </div>
        <Space>
          <Button icon={<DownloadOutlined />} onClick={exportCSV}>导出CSV</Button>
        </Space>
      </div>

      {stats && (
        <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
          <Col xs={12} md={6}>
            <Card size="small">
              <Statistic
                title="检测总数"
                value={totalDetections}
                prefix={<BarChartOutlined />}
                valueStyle={{ color: '#fa8c16' }}
              />
            </Card>
          </Col>
          <Col xs={12} md={6}>
            <Card size="small">
              <Statistic
                title="确认缺陷"
                value={stats.reviews.by_status.confirmed_defect || 0}
                valueStyle={{ color: '#f5222d' }}
                prefix={<FileImageOutlined />}
              />
            </Card>
          </Col>
          <Col xs={12} md={6}>
            <Card size="small">
              <Statistic
                title="误报数量"
                value={stats.reviews.by_status.false_positive || 0}
                valueStyle={{ color: '#52c41a' }}
                prefix={<DashboardOutlined />}
              />
            </Card>
          </Col>
          <Col xs={12} md={6}>
            <Card size="small">
              <Statistic
                title="平均置信度"
                value={(stats.detections.avg_confidence * 100).toFixed(1)}
                suffix="%"
                valueStyle={{ color: '#1890ff' }}
              />
            </Card>
          </Col>
        </Row>
      )}

      <Card style={{ marginBottom: 16 }} title={<span><FilterOutlined style={{ marginRight: 8 }} />查询条件</span>}>
        <Row gutter={[16, 16]} align="middle">
          <Col xs={24} sm={12} md={6}>
            <Input
              placeholder="风机编号"
              value={filterTurbine}
              onChange={e => setFilterTurbine(e.target.value)}
              allowClear
            />
          </Col>
          <Col xs={24} sm={12} md={6}>
            <Input
              placeholder="叶片编号 (如: 1, A)"
              value={filterBlade}
              onChange={e => setFilterBlade(e.target.value)}
              allowClear
            />
          </Col>
          <Col xs={24} sm={12} md={4}>
            <Select
              placeholder="缺陷类型"
              value={filterDefectType}
              onChange={setFilterDefectType}
              allowClear
              style={{ width: '100%' }}
            >
              {(Object.keys(DEFECT_TYPE_LABELS) as DefectType[]).map(t => (
                <Option key={t} value={t}>{DEFECT_TYPE_LABELS[t]}</Option>
              ))}
            </Select>
          </Col>
          <Col xs={24} sm={12} md={4}>
            <Select
              placeholder="复核状态"
              value={filterStatus}
              onChange={setFilterStatus}
              allowClear
              style={{ width: '100%' }}
            >
              {(Object.keys(DEFECT_STATUS_LABELS) as DefectStatus[]).map(s => (
                <Option key={s} value={s}>{DEFECT_STATUS_LABELS[s]}</Option>
              ))}
            </Select>
          </Col>
          <Col xs={24} sm={12} md={4}>
            <InputNumber2
              placeholder="批次ID"
              value={filterBatchId}
              onChange={v => setFilterBatchId(v)}
              allowClear
            />
          </Col>
          <Col xs={24} md={12}>
            <div style={{ padding: '0 8px' }}>
              <div style={{ fontSize: 12, color: '#666', marginBottom: 4 }}>
                置信度区间: {(confidenceRange[0] * 100).toFixed(0)}% ~ {(confidenceRange[1] * 100).toFixed(0)}%
              </div>
              <Slider
                range
                min={0}
                max={1}
                step={0.01}
                value={confidenceRange}
                onChange={v => setConfidenceRange(v as [number, number])}
              />
            </div>
          </Col>
          <Col xs={24} md={12}>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
              <Button onClick={handleReset}>重置</Button>
              <Button type="primary" icon={<SearchOutlined />} onClick={handleSearch}>查询</Button>
            </div>
          </Col>
        </Row>
      </Card>

      <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
        <Col xs={24} md={12}>
          <Card size="small" title="缺陷类型分布">
            <Row gutter={[8, 8]}>
              {typeSummary.map(([t, count]) => (
                <Col xs={12} key={t}>
                  <div style={{
                    padding: 12,
                    border: `1px solid ${DEFECT_TYPE_COLORS[t]}33`,
                    borderRadius: 6,
                    background: `${DEFECT_TYPE_COLORS[t]}0a`,
                  }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <Tag color={DEFECT_TYPE_COLORS[t]} style={{ margin: 0 }}>
                        {DEFECT_TYPE_LABELS[t]}
                      </Tag>
                      <span style={{ fontSize: 18, fontWeight: 600, color: DEFECT_TYPE_COLORS[t] }}>
                        {count}
                      </span>
                    </div>
                    <Progress
                      percent={totalDetections ? Math.round((count / totalDetections) * 100) : 0}
                      showInfo={false}
                      size="small"
                      strokeColor={DEFECT_TYPE_COLORS[t]}
                      style={{ marginTop: 8 }}
                    />
                  </div>
                </Col>
              ))}
            </Row>
          </Card>
        </Col>
        <Col xs={24} md={12}>
          <Card size="small" title="复核状态分布">
            <Row gutter={[8, 8]}>
              {statusSummary.map(([s, count]) => (
                <Col xs={12} key={s}>
                  <div style={{
                    padding: 12,
                    borderRadius: 6,
                    background: '#fafafa',
                    border: '1px solid #f0f0f0',
                  }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <Tag color={DEFECT_STATUS_COLORS[s]} style={{ margin: 0 }}>
                        {DEFECT_STATUS_LABELS[s]}
                      </Tag>
                      <span style={{ fontSize: 18, fontWeight: 600 }}>{count}</span>
                    </div>
                    <Progress
                      percent={Math.round((count / totalReviews) * 100)}
                      showInfo={false}
                      size="small"
                      style={{ marginTop: 8 }}
                    />
                  </div>
                </Col>
              ))}
            </Row>
          </Card>
        </Col>
      </Row>

      <Card bordered={false} title={`查询结果 (${total} 条)`}>
        {data.length === 0 && !loading ? (
          <Empty description="暂无数据，请调整查询条件" style={{ padding: 60 }} />
        ) : (
          <Table
            rowKey="id"
            loading={loading}
            columns={columns}
            dataSource={data}
            pagination={{
              current: page,
              pageSize,
              total,
              showSizeChanger: true,
              showQuickJumper: true,
              onChange: (p, ps) => { setPage(p); setPageSize(ps) },
              showTotal: t => `共 ${t} 条`,
            }}
            scroll={{ x: 1300 }}
          />
        )}
      </Card>
    </div>
  )
}

import { InputNumber } from 'antd'
function InputNumber2(props: any) {
  return <InputNumber {...props} style={{ width: '100%' }} />
}
