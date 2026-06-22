import { useEffect, useState } from 'react'
import {
  Card, Table, Button, Space, Tag, Select, Input, Image,
  Modal, Form, Row, Col, message, Checkbox, Tooltip, Empty, Progress
} from 'antd'
import {
  CheckCircleOutlined, CloseCircleOutlined, RetweetOutlined,
  EyeOutlined, FilterOutlined
} from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import { apiClient } from '../api/client'
import type { ReviewLabel, DefectStatus, DefectType, PaginatedResponse } from '../types'
import {
  DEFECT_TYPE_LABELS, DEFECT_TYPE_COLORS,
  DEFECT_STATUS_LABELS, DEFECT_STATUS_COLORS
} from '../types'

const { Option } = Select

interface EnhancedReview extends ReviewLabel {
  image?: {
    id: number
    thumbnail_path?: string
    original_filename: string
  }
  detection?: { confidence: number }
  turbine?: { turbine_code: string; farm_name: string }
  blade?: { blade_number: string }
}

export default function ReviewList() {
  const navigate = useNavigate()
  const [loading, setLoading] = useState(false)
  const [data, setData] = useState<EnhancedReview[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)

  const [filterTurbine, setFilterTurbine] = useState<string | undefined>()
  const [filterBlade, setFilterBlade] = useState<string | undefined>()
  const [filterDefectType, setFilterDefectType] = useState<DefectType | undefined>()
  const [filterStatus, setFilterStatus] = useState<DefectStatus | undefined>()
  const [filterPending, setFilterPending] = useState(true)

  const [selectedIds, setSelectedIds] = useState<number[]>([])
  const [batchModalOpen, setBatchModalOpen] = useState(false)
  const [batchStatus, setBatchStatus] = useState<DefectStatus>('confirmed_defect')
  const [batchNotes, setBatchNotes] = useState('')
  const [batchRunning, setBatchRunning] = useState(false)

  const loadData = async () => {
    setLoading(true)
    try {
      const result: PaginatedResponse<EnhancedReview> = await apiClient.queryDefects({
        turbine_code: filterTurbine,
        blade_number: filterBlade,
        defect_type: filterDefectType,
        defect_status: filterPending ? 'pending_review' : filterStatus,
        page,
        page_size: pageSize,
      })
      setData(result.items || [])
      setTotal(result.total || 0)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { loadData() }, [page, pageSize, filterPending])

  const handleSearch = () => {
    setPage(1)
    loadData()
  }

  const handleReset = () => {
    setFilterTurbine(undefined)
    setFilterBlade(undefined)
    setFilterDefectType(undefined)
    setFilterStatus(undefined)
    setFilterPending(true)
    setPage(1)
    setTimeout(loadData, 50)
  }

  const handleQuickAction = async (item: EnhancedReview, status: DefectStatus) => {
    try {
      await apiClient.updateReview(item.id, {
        defect_status: status,
        overrides_detection: true,
        reviewer_name: '批量复核员',
      })
      message.success(`已标记为「${DEFECT_STATUS_LABELS[status]}」`)
      loadData()
    } catch (e: any) {
      message.error(e?.response?.data?.detail || '操作失败')
    }
  }

  const handleBatchReview = async () => {
    if (selectedIds.length === 0) return
    setBatchRunning(true)
    try {
      const result = await apiClient.batchReview(
        selectedIds.map(id => ({
          review_id: id,
          defect_status: batchStatus,
          reviewer_name: '批量复核员',
          reviewer_notes: batchNotes,
        }))
      )
      message.success(`批量处理完成: 成功 ${result.updated?.length || 0}，失败 ${result.failed?.length || 0}`)
      setBatchModalOpen(false)
      setSelectedIds([])
      setBatchNotes('')
      loadData()
    } catch (e: any) {
      message.error(e?.response?.data?.detail || '批量处理失败')
    } finally {
      setBatchRunning(false)
    }
  }

  const columns = [
    {
      title: '缩略图',
      width: 100,
      render: (_: any, r: EnhancedReview) => (
        r.image?.id ? (
          <Image
            width={80}
            height={60}
            src={apiClient.getImageThumbUrl(r.image.id)}
            style={{ objectFit: 'cover', borderRadius: 4, cursor: 'pointer' }}
            onClick={() => navigate(`/review?imageId=${r.image.id}`)}
            preview={{ src: apiClient.getImageRawUrl(r.image.id) }}
          />
        ) : <div style={{ width: 80, height: 60, background: '#f0f0f0', borderRadius: 4 }} />
      ),
    },
    {
      title: '风机/叶片',
      width: 140,
      render: (_: any, r: EnhancedReview) => (
        <div>
          <div style={{ fontWeight: 500 }}>{r.turbine?.turbine_code || '-'}</div>
          <div style={{ fontSize: 12, color: '#666' }}>叶片 {r.blade?.blade_number || '-'}</div>
          <div style={{ fontSize: 11, color: '#999' }}>{r.turbine?.farm_name || ''}</div>
        </div>
      ),
    },
    {
      title: '缺陷类型',
      dataIndex: 'defect_type',
      key: 'defect_type',
      width: 110,
      render: (t: DefectType) => (
        <Tag color={DEFECT_TYPE_COLORS[t]} style={{ margin: 0 }}>
          {DEFECT_TYPE_LABELS[t]}
        </Tag>
      ),
    },
    {
      title: '置信度',
      dataIndex: ['detection', 'confidence'],
      key: 'confidence',
      width: 100,
      render: (c: number) => c !== undefined ? (
        <div>
          <Progress
            percent={Math.round(c * 100)}
            size="small"
            strokeColor={c > 0.85 ? '#52c41a' : c > 0.7 ? '#fa8c16' : '#f5222d'}
            showInfo={false}
            style={{ width: 60, margin: 0 }}
          />
          <div style={{ fontSize: 12, marginTop: 2 }}>{(c * 100).toFixed(1)}%</div>
        </div>
      ) : <span style={{ color: '#999' }}>人工</span>,
    },
    {
      title: '热异常评分',
      dataIndex: 'thermal_anomaly_score',
      key: 'thermal',
      width: 100,
      render: (s: number) => s !== undefined && s !== null ? (
        <span style={{
          color: s > 7 ? '#f5222d' : s > 4 ? '#fa8c16' : '#52c41a',
          fontWeight: 500,
        }}>{s.toFixed(1)}/10</span>
      ) : '-',
    },
    {
      title: '复核状态',
      dataIndex: 'defect_status',
      key: 'status',
      width: 110,
      render: (s: DefectStatus) => (
        <Tag color={DEFECT_STATUS_COLORS[s]} style={{ margin: 0 }}>
          {DEFECT_STATUS_LABELS[s]}
        </Tag>
      ),
    },
    {
      title: '类型',
      key: 'override',
      width: 80,
      render: (_: any, r: EnhancedReview) => (
        <Space direction="vertical" size={2}>
          {r.is_manual_annotation && <Tag color="purple" style={{ margin: 0 }}>人工标注</Tag>}
          {r.overrides_detection && <Tag color="orange" style={{ margin: 0 }}>覆盖模型</Tag>}
          {!r.is_manual_annotation && !r.overrides_detection && <Tag style={{ margin: 0 }}>模型</Tag>}
        </Space>
      ),
    },
    {
      title: '操作',
      key: 'action',
      width: 260,
      render: (_: any, r: EnhancedReview) => (
        <Space size="small" wrap>
          <Tooltip title="查看详情">
            <Button
              type="link"
              size="small"
              icon={<EyeOutlined />}
              onClick={() => navigate(`/review?imageId=${r.image?.id}`)}
            >查看</Button>
          </Tooltip>
          <Tooltip title="确认缺陷">
            <Button
              type="link"
              size="small"
              icon={<CheckCircleOutlined style={{ color: '#52c41a' }} />}
              onClick={() => handleQuickAction(r, 'confirmed_defect')}
            >确认</Button>
          </Tooltip>
          <Tooltip title="标记为误报">
            <Button
              type="link"
              size="small"
              icon={<CloseCircleOutlined style={{ color: '#52c41a' }} />}
              onClick={() => handleQuickAction(r, 'false_positive')}
            >误报</Button>
          </Tooltip>
          <Tooltip title="需复拍">
            <Button
              type="link"
              size="small"
              icon={<RetweetOutlined />}
              onClick={() => handleQuickAction(r, 'needs_reshoot')}
            >复拍</Button>
          </Tooltip>
        </Space>
      ),
    },
  ]

  return (
    <div>
      <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div style={{ fontSize: 20, fontWeight: 600 }}>人工复核工作台</div>
        <Space>
          {selectedIds.length > 0 && (
            <Button type="primary" onClick={() => setBatchModalOpen(true)}>
              批量处理 ({selectedIds.length})
            </Button>
          )}
        </Space>
      </div>

      <Card style={{ marginBottom: 16 }}>
        <Row gutter={[16, 12]} align="middle">
          <Col xs={24} sm={12} md={6}>
            <Input
              placeholder="风机编号"
              value={filterTurbine}
              onChange={e => setFilterTurbine(e.target.value)}
              allowClear
              prefix={<FilterOutlined />}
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
            <Checkbox checked={filterPending} onChange={e => setFilterPending(e.target.checked)}>
              仅显示待复核
            </Checkbox>
          </Col>
          <Col xs={24} md={4}>
            <Space>
              <Button type="primary" onClick={handleSearch}>查询</Button>
              <Button onClick={handleReset}>重置</Button>
            </Space>
          </Col>
        </Row>
        {!filterPending && (
          <div style={{ marginTop: 12 }}>
            <div style={{ fontSize: 12, color: '#666', marginBottom: 4 }}>复核状态筛选:</div>
            <Space wrap>
              {(Object.keys(DEFECT_STATUS_LABELS) as DefectStatus[]).map(s => (
                <Tag.CheckableTag
                  key={s}
                  checked={filterStatus === s}
                  onChange={checked => setFilterStatus(checked ? s : undefined)}
                  style={{
                    border: `1px solid ${
                      s === 'confirmed_defect' ? '#f5222d' :
                      s === 'false_positive' ? '#52c41a' :
                      s === 'needs_reshoot' ? '#1890ff' : '#fa8c16'
                    }`,
                    color: filterStatus === s ? '#fff' :
                      s === 'confirmed_defect' ? '#f5222d' :
                      s === 'false_positive' ? '#52c41a' :
                      s === 'needs_reshoot' ? '#1890ff' : '#fa8c16',
                    background: filterStatus === s ? (
                      s === 'confirmed_defect' ? '#f5222d' :
                      s === 'false_positive' ? '#52c41a' :
                      s === 'needs_reshoot' ? '#1890ff' : '#fa8c16'
                    ) : 'transparent',
                  }}
                >
                  {DEFECT_STATUS_LABELS[s]}
                </Tag.CheckableTag>
              ))}
            </Space>
          </div>
        )}
      </Card>

      <Card bordered={false}>
        {data.length === 0 && !loading ? (
          <Empty
            description={filterPending ? '暂无待复核的缺陷，干得漂亮！' : '暂无符合条件的数据'}
            style={{ padding: 60 }}
          />
        ) : (
          <Table
            rowKey="id"
            loading={loading}
            columns={columns}
            dataSource={data}
            rowSelection={{
              selectedRowKeys: selectedIds as any,
              onChange: (keys) => setSelectedIds(keys as number[]),
            }}
            pagination={{
              current: page,
              pageSize,
              total,
              showSizeChanger: true,
              onChange: (p, ps) => { setPage(p); setPageSize(ps) },
              showTotal: t => `共 ${t} 条记录，待复核优先显示`,
            }}
            scroll={{ x: 1100 }}
          />
        )}
      </Card>

      <Modal
        title={`批量复核 (${selectedIds.length} 项)`}
        open={batchModalOpen}
        onCancel={() => setBatchModalOpen(false)}
        footer={null}
        width={480}
      >
        <Form layout="vertical">
          <Form.Item label="复核状态" required>
            <Select value={batchStatus} onChange={setBatchStatus} style={{ width: '100%' }}>
              {(Object.keys(DEFECT_STATUS_LABELS) as DefectStatus[]).map(s => (
                <Option key={s} value={s}>{DEFECT_STATUS_LABELS[s]}</Option>
              ))}
            </Select>
          </Form.Item>
          <Form.Item label="复核备注">
            <Input.TextArea
              rows={3}
              value={batchNotes}
              onChange={e => setBatchNotes(e.target.value)}
              placeholder="选填，统一批量备注"
            />
          </Form.Item>
          <div style={{
            padding: 12,
            background: batchStatus === 'confirmed_defect' ? '#fff1f0' :
              batchStatus === 'false_positive' ? '#f6ffed' :
              batchStatus === 'needs_reshoot' ? '#e6f7ff' : '#fffbe6',
            borderRadius: 6,
            marginBottom: 16,
          }}>
            即将将 <strong>{selectedIds.length}</strong> 条记录标记为
            <strong style={{ marginLeft: 4 }}>「{DEFECT_STATUS_LABELS[batchStatus]}」</strong>
          </div>
          <div style={{ textAlign: 'right' }}>
            <Space>
              <Button onClick={() => setBatchModalOpen(false)}>取消</Button>
              <Button type="primary" loading={batchRunning} onClick={handleBatchReview}>
                确认批量处理
              </Button>
            </Space>
          </div>
        </Form>
      </Modal>
    </div>
  )
}
