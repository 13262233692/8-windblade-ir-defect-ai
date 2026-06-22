import { useEffect, useState } from 'react'
import {
  Card, Table, Tag, Button, Space, Row, Col, Statistic, Select, DatePicker,
  Modal, Form, Input, InputNumber, message, Drawer, Descriptions, Divider,
  Popconfirm, Image, Slider, Empty, Checkbox, Alert
} from 'antd'
import {
  CameraOutlined, PlayCircleOutlined, CheckCircleOutlined,
  CloseCircleOutlined, HistoryOutlined,
  RocketOutlined, WarningOutlined, FileTextOutlined,
  EnvironmentOutlined, EditOutlined
} from '@ant-design/icons'
import dayjs from 'dayjs'
import type { TablePaginationConfig } from 'antd'
import { apiClient } from '../api/client'
import type {
  ReshootTask, ReshootStats, ReshootTaskStatus, ReshootSeverity,
  ReshootDispatchResult, DefectType
} from '../types'
import {
  DEFECT_TYPE_LABELS, DEFECT_TYPE_COLORS,
  RESHOOT_STATUS_LABELS, RESHOOT_STATUS_COLORS,
  RESHOOT_SEVERITY_LABELS, RESHOOT_SEVERITY_COLORS,
} from '../types'

const { RangePicker } = DatePicker
const { TextArea } = Input
const { Option } = Select

export default function ReshootTasks() {
  const [loading, setLoading] = useState(false)
  const [tasks, setTasks] = useState<ReshootTask[]>([])
  const [total, setTotal] = useState(0)
  const [stats, setStats] = useState<ReshootStats | null>(null)
  const [pagination, setPagination] = useState({ current: 1, pageSize: 15 })

  const [statusFilter, setStatusFilter] = useState<ReshootTaskStatus | undefined>()
  const [severityFilter, setSeverityFilter] = useState<ReshootSeverity | undefined>()
  const [onlyOverdue, setOnlyOverdue] = useState(false)

  const [dispatchModalOpen, setDispatchModalOpen] = useState(false)
  const [dispatchForm] = Form.useForm()
  const [dispatching, setDispatching] = useState(false)

  const [detailDrawerOpen, setDetailDrawerOpen] = useState(false)
  const [selectedTask, setSelectedTask] = useState<ReshootTask | null>(null)

  const [editModalOpen, setEditModalOpen] = useState(false)
  const [editForm] = Form.useForm()

  const [closeModalOpen, setCloseModalOpen] = useState(false)
  const [closeAction, setCloseAction] = useState<'complete' | 'cancel'>('complete')
  const [closeForm] = Form.useForm()

  const [turbines, setTurbines] = useState<any[]>([])
  const [blades, setBlades] = useState<any[]>([])
  const [selectedTurbine, setSelectedTurbine] = useState<number | undefined>()
  const [selectedBlade, setSelectedBlade] = useState<number | undefined>()

  const loadStats = async () => {
    try {
      const data = await apiClient.getReshootStats(selectedTurbine, selectedBlade)
      setStats(data)
    } catch (e) {
      // ignore
    }
  }

  const loadTurbines = async () => {
    try {
      const data = await apiClient.listTurbines(0, 100)
      setTurbines(data.items || [])
    } catch (e) {
      // ignore
    }
  }

  const loadBlades = async (turbineId: number) => {
    try {
      const data = await apiClient.listBlades(turbineId)
      setBlades(data || [])
    } catch (e) {
      setBlades([])
    }
  }

  const loadTasks = async (page = 1, pageSize = 15) => {
    setLoading(true)
    try {
      const params: any = { page, page_size: pageSize }
      if (selectedTurbine) params.turbine_id = selectedTurbine
      if (selectedBlade) params.blade_id = selectedBlade
      if (statusFilter) params.task_status = statusFilter
      if (severityFilter) params.severity = severityFilter
      if (onlyOverdue) params.only_overdue = true

      const data = await apiClient.listReshootTasks(params)
      setTasks(data.items || [])
      setTotal(data.total || 0)
      setPagination({ current: page, pageSize })
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadTurbines()
    loadStats()
    loadTasks(1, pagination.pageSize)
  }, [selectedTurbine, selectedBlade, statusFilter, severityFilter, onlyOverdue])

  useEffect(() => {
    if (selectedTurbine) {
      loadBlades(selectedTurbine)
    } else {
      setBlades([])
      setSelectedBlade(undefined)
    }
  }, [selectedTurbine])

  const handleDispatch = async () => {
    try {
      const values = await dispatchForm.validateFields()
      setDispatching(true)
      const params: any = {}
      if (values.turbine_id) params.turbine_id = values.turbine_id
      if (values.blade_id) params.blade_id = values.blade_id
      if (values.min_severity) params.min_severity = values.min_severity
      if (values.min_thermal_score !== undefined) params.min_thermal_score = values.min_thermal_score
      if (values.defect_type) params.defect_type = values.defect_type
      if (values.auto_assign_to) params.auto_assign_to = values.auto_assign_to
      if (values.deadline_days) params.deadline_days = values.deadline_days

      const result: ReshootDispatchResult = await apiClient.dispatchReshootTasks(params)
      message.success(
        `派发完成：成功创建 ${result.tasks_created} 个任务，` +
        `${result.tasks_skipped_existing} 个已存在任务跳过，` +
        `${result.tasks_skipped_invalid} 个无效跳过`
      )
      setDispatchModalOpen(false)
      dispatchForm.resetFields()
      loadTasks(pagination.current, pagination.pageSize)
      loadStats()
    } catch (e: any) {
      message.error(e?.response?.data?.detail || '派发失败')
    } finally {
      setDispatching(false)
    }
  }

  const handleViewDetail = (task: ReshootTask) => {
    setSelectedTask(task)
    setDetailDrawerOpen(true)
  }

  const handleEdit = (task: ReshootTask) => {
    setSelectedTask(task)
    editForm.setFieldsValue({
      task_status: task.task_status,
      assigned_to: task.assigned_to,
      severity: task.severity,
      priority: task.priority,
      deadline: task.deadline ? dayjs(task.deadline) : undefined,
      notes: task.notes,
      suggested_camera_angle: task.suggested_camera_angle,
      thermal_position_hint: task.thermal_position_hint,
    })
    setEditModalOpen(true)
  }

  const handleEditSubmit = async () => {
    if (!selectedTask) return
    try {
      const values = await editForm.validateFields()
      const payload: any = { ...values }
      if (values.deadline) payload.deadline = values.deadline.toISOString()
      delete payload.deadline
      await apiClient.updateReshootTask(selectedTask.id, payload)
      message.success('更新成功')
      setEditModalOpen(false)
      loadTasks(pagination.current, pagination.pageSize)
      loadStats()
    } catch (e: any) {
      message.error(e?.response?.data?.detail || '更新失败')
    }
  }

  const openCloseModal = (task: ReshootTask, action: 'complete' | 'cancel') => {
    setSelectedTask(task)
    setCloseAction(action)
    closeForm.resetFields()
    setCloseModalOpen(true)
  }

  const handleClose = async () => {
    if (!selectedTask) return
    try {
      const values = await closeForm.validateFields()
      if (closeAction === 'complete') {
        await apiClient.completeReshootTask(selectedTask.id, values.closed_by, values.closure_notes)
        message.success('任务已标记完成')
      } else {
        await apiClient.cancelReshootTask(selectedTask.id, values.closed_by, values.closure_notes)
        message.success('任务已取消')
      }
      setCloseModalOpen(false)
      loadTasks(pagination.current, pagination.pageSize)
      loadStats()
    } catch (e: any) {
      message.error(e?.response?.data?.detail || '操作失败')
    }
  }

  const handleTableChange = (p: TablePaginationConfig) => {
    loadTasks(p.current || 1, p.pageSize || 15)
  }

  const isOverdue = (task: ReshootTask) => {
    if (task.task_status === 'completed' || task.task_status === 'cancelled') return false
    return dayjs(task.deadline).isBefore(dayjs())
  }

  const columns = [
    {
      title: '任务编号',
      dataIndex: 'task_code',
      key: 'task_code',
      width: 130,
      render: (v: string, r: ReshootTask) => (
        <Space>
          <CameraOutlined />
          <a onClick={() => handleViewDetail(r)}>{v}</a>
        </Space>
      ),
    },
    {
      title: '缺陷类型',
      dataIndex: 'defect_type',
      key: 'defect_type',
      width: 100,
      render: (v: DefectType) => (
        <Tag color={DEFECT_TYPE_COLORS[v]}>{DEFECT_TYPE_LABELS[v]}</Tag>
      ),
    },
    {
      title: '严重度',
      dataIndex: 'severity',
      key: 'severity',
      width: 80,
      render: (v: ReshootSeverity) => (
        <span style={{ color: RESHOOT_SEVERITY_COLORS[v], fontWeight: 600 }}>
          {RESHOOT_SEVERITY_LABELS[v]}
        </span>
      ),
    },
    {
      title: '状态',
      dataIndex: 'task_status',
      key: 'task_status',
      width: 90,
      render: (v: ReshootTaskStatus, r: ReshootTask) => (
        <Space direction="vertical" size={0}>
          <Tag color={RESHOOT_STATUS_COLORS[v]} style={{ margin: 0 }}>
            {RESHOOT_STATUS_LABELS[v]}
          </Tag>
          {isOverdue(r) && (
            <Tag color="red" style={{ margin: 0, marginTop: 2 }} icon={<WarningOutlined />}>
              已逾期
            </Tag>
          )}
        </Space>
      ),
    },
    {
      title: '热异常位置',
      dataIndex: 'thermal_position_hint',
      key: 'thermal_position_hint',
      width: 110,
      ellipsis: true,
    },
    {
      title: '建议拍摄角度',
      dataIndex: 'suggested_camera_angle',
      key: 'suggested_camera_angle',
      width: 110,
      render: (v?: number) => (v !== undefined ? `${v}°` : '-'),
    },
    {
      title: '飞行高度',
      dataIndex: 'flight_altitude_meters',
      key: 'flight_altitude_meters',
      width: 80,
      render: (v?: number) => (v ? `${v}m` : '-'),
    },
    {
      title: '优先级',
      dataIndex: 'priority',
      key: 'priority',
      width: 60,
      align: 'center' as const,
      render: (v: number) => (
        <span style={{
          color: v >= 8 ? '#f5222d' : v >= 5 ? '#fa8c16' : '#52c41a',
          fontWeight: 600,
        }}>
          {v}
        </span>
      ),
    },
    {
      title: '截止日期',
      dataIndex: 'deadline',
      key: 'deadline',
      width: 110,
      render: (v: string, r: ReshootTask) => (
        <span style={{ color: isOverdue(r) ? '#f5222d' : undefined }}>
          {dayjs(v).format('YYYY-MM-DD')}
        </span>
      ),
    },
    {
      title: '指派给',
      dataIndex: 'assigned_to',
      key: 'assigned_to',
      width: 80,
      ellipsis: true,
    },
    {
      title: '操作',
      key: 'actions',
      fixed: 'right' as const,
      width: 180,
      render: (_: any, r: ReshootTask) => (
        <Space size="small">
          <Button size="small" icon={<FileTextOutlined />} onClick={() => handleViewDetail(r)}>
            详情
          </Button>
          {r.task_status !== 'completed' && r.task_status !== 'cancelled' && (
            <>
              <Button size="small" onClick={() => handleEdit(r)}>编辑</Button>
              <Popconfirm
                title="标记任务完成？"
                onConfirm={() => openCloseModal(r, 'complete')}
                okText="确认"
                cancelText="取消"
              >
                <Button size="small" type="primary" icon={<CheckCircleOutlined />}>
                  完成
                </Button>
              </Popconfirm>
              <Popconfirm
                title="取消该复拍任务？"
                onConfirm={() => openCloseModal(r, 'cancel')}
                okText="确认"
                cancelText="取消"
              >
                <Button size="small" danger icon={<CloseCircleOutlined />}>
                  取消
                </Button>
              </Popconfirm>
            </>
          )}
        </Space>
      ),
    },
  ]

  return (
    <div>
      <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span style={{ fontSize: 20, fontWeight: 600 }}>复拍任务管理</span>
        <Space>
          <Button icon={<HistoryOutlined />} onClick={() => { loadStats(); loadTasks(pagination.current, pagination.pageSize) }}>
            刷新
          </Button>
          <Button
            type="primary"
            icon={<RocketOutlined />}
            onClick={() => setDispatchModalOpen(true)}
          >
            批量派发复拍任务
          </Button>
        </Space>
      </div>

      {stats && (
        <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
          <Col xs={24} sm={12} md={6}>
            <Card>
              <Statistic title="待执行" value={stats.open} valueStyle={{ color: '#fa8c16' }} prefix={<HistoryOutlined />} />
            </Card>
          </Col>
          <Col xs={24} sm={12} md={6}>
            <Card>
              <Statistic title="进行中" value={stats.in_progress} valueStyle={{ color: '#1890ff' }} prefix={<PlayCircleOutlined />} />
            </Card>
          </Col>
          <Col xs={24} sm={12} md={6}>
            <Card>
              <Statistic title="已逾期" value={stats.overdue} valueStyle={{ color: '#f5222d' }} prefix={<WarningOutlined />} />
            </Card>
          </Col>
          <Col xs={24} sm={12} md={6}>
            <Card>
              <Statistic title="已完成" value={stats.completed} valueStyle={{ color: '#52c41a' }} prefix={<CheckCircleOutlined />} />
            </Card>
          </Col>
        </Row>
      )}

      <Card style={{ marginBottom: 16 }}>
        <Space wrap size="middle">
          <Space size="small">
            <span style={{ color: '#666' }}>风机:</span>
            <Select
              placeholder="全部风机"
              style={{ width: 180 }}
              allowClear
              value={selectedTurbine}
              onChange={setSelectedTurbine}
            >
              {turbines.map(t => (
                <Option key={t.id} value={t.id}>{t.turbine_code} - {t.farm_name}</Option>
              ))}
            </Select>
          </Space>
          <Space size="small">
            <span style={{ color: '#666' }}>叶片:</span>
            <Select
              placeholder="全部叶片"
              style={{ width: 140 }}
              allowClear
              value={selectedBlade}
              onChange={setSelectedBlade}
              disabled={!selectedTurbine}
            >
              {blades.map(b => (
                <Option key={b.id} value={b.id}>叶片 {b.blade_number}</Option>
              ))}
            </Select>
          </Space>
          <Space size="small">
            <span style={{ color: '#666' }}>状态:</span>
            <Select
              placeholder="全部状态"
              style={{ width: 120 }}
              allowClear
              value={statusFilter}
              onChange={setStatusFilter}
            >
              <Option value="open">待执行</Option>
              <Option value="in_progress">进行中</Option>
              <Option value="completed">已完成</Option>
              <Option value="cancelled">已取消</Option>
            </Select>
          </Space>
          <Space size="small">
            <span style={{ color: '#666' }}>严重度:</span>
            <Select
              placeholder="全部"
              style={{ width: 100 }}
              allowClear
              value={severityFilter}
              onChange={setSeverityFilter}
            >
              <Option value="low">低</Option>
              <Option value="medium">中</Option>
              <Option value="high">高</Option>
              <Option value="critical">致命</Option>
            </Select>
          </Space>
          <Space size="small">
            <Checkbox checked={onlyOverdue} onChange={e => setOnlyOverdue(e.target.checked)}>
              仅显示逾期
            </Checkbox>
          </Space>
        </Space>
      </Card>

      <Card>
        <Table
          dataSource={tasks}
          columns={columns}
          rowKey="id"
          loading={loading}
          pagination={{
            ...pagination,
            total,
            showSizeChanger: true,
            showQuickJumper: true,
            showTotal: (t, range) => `第 ${range[0]}-${range[1]} 条，共 ${t} 条`,
          }}
          onChange={handleTableChange}
          scroll={{ x: 1300 }}
          locale={{ emptyText: <Empty description="暂无复拍任务" /> }}
        />
      </Card>

      <Modal
        title="批量派发复拍任务"
        open={dispatchModalOpen}
        onCancel={() => setDispatchModalOpen(false)}
        footer={null}
        width={680}
        destroyOnClose
      >
        <Alert
          message="自动为所有标记为「需复拍」的缺陷创建无人机复拍任务"
          type="info"
          showIcon
          style={{ marginBottom: 16 }}
        />
        <Form form={dispatchForm} layout="vertical" onFinish={handleDispatch}>
          <Row gutter={16}>
            <Col xs={24} sm={12}>
              <Form.Item name="turbine_id" label="筛选风机">
                <Select placeholder="不限" allowClear>
                  {turbines.map(t => (
                    <Option key={t.id} value={t.id}>{t.turbine_code} - {t.farm_name}</Option>
                  ))}
                </Select>
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item name="min_severity" label="最小严重度" initialValue="medium">
                <Select>
                  <Option value="low">低</Option>
                  <Option value="medium">中</Option>
                  <Option value="high">高</Option>
                  <Option value="critical">致命</Option>
                </Select>
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={16}>
            <Col xs={24} sm={12}>
              <Form.Item name="min_thermal_score" label="最小热异常评分 (0-10)">
                <Slider min={0} max={10} step={0.5} />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item name="defect_type" label="缺陷类型">
                <Select placeholder="不限" allowClear>
                  <Option value="debonding">叶片脱粘</Option>
                  <Option value="water_intrusion">进水</Option>
                  <Option value="lightning_hotspot">雷击热斑</Option>
                  <Option value="edge_crack">边缘裂纹</Option>
                </Select>
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={16}>
            <Col xs={24} sm={12}>
              <Form.Item name="deadline_days" label="截止期限（天）" initialValue={7}>
                <InputNumber min={1} max={90} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item name="auto_assign_to" label="自动指派给">
                <Input placeholder="飞手姓名" />
              </Form.Item>
            </Col>
          </Row>
          <div style={{ textAlign: 'right', marginTop: 8 }}>
            <Space>
              <Button onClick={() => setDispatchModalOpen(false)}>取消</Button>
              <Button type="primary" htmlType="submit" loading={dispatching} icon={<RocketOutlined />}>
                开始派发
              </Button>
            </Space>
          </div>
        </Form>
      </Modal>

      <Drawer
        title={`复拍任务详情 - ${selectedTask?.task_code}`}
        placement="right"
        width={520}
        open={detailDrawerOpen}
        onClose={() => setDetailDrawerOpen(false)}
        destroyOnClose
      >
        {selectedTask && (
          <div>
            <Descriptions column={1} size="small" bordered>
              <Descriptions.Item label="任务编号">
                <Space>
                  <CameraOutlined style={{ color: '#1890ff' }} />
                  {selectedTask.task_code}
                </Space>
              </Descriptions.Item>
              <Descriptions.Item label="状态">
                <Tag color={RESHOOT_STATUS_COLORS[selectedTask.task_status]}>
                  {RESHOOT_STATUS_LABELS[selectedTask.task_status]}
                </Tag>
                {isOverdue(selectedTask) && (
                  <Tag color="red" style={{ marginLeft: 4 }} icon={<WarningOutlined />}>已逾期</Tag>
                )}
              </Descriptions.Item>
              <Descriptions.Item label="缺陷类型">
                <Tag color={DEFECT_TYPE_COLORS[selectedTask.defect_type]}>
                  {DEFECT_TYPE_LABELS[selectedTask.defect_type]}
                </Tag>
              </Descriptions.Item>
              <Descriptions.Item label="严重度">
                <span style={{ color: RESHOOT_SEVERITY_COLORS[selectedTask.severity], fontWeight: 600 }}>
                  {RESHOOT_SEVERITY_LABELS[selectedTask.severity]}
                </span>
                {' '}(优先级 {selectedTask.priority})
              </Descriptions.Item>
              <Descriptions.Item label="热异常评分">
                {selectedTask.thermal_anomaly_score !== undefined
                  ? selectedTask.thermal_anomaly_score.toFixed(1) + ' / 10'
                  : '-'}
              </Descriptions.Item>
              <Descriptions.Item label="热异常位置">
                <Space><EnvironmentOutlined />{selectedTask.thermal_position_hint || '-'}</Space>
              </Descriptions.Item>
              <Descriptions.Item label="位置坐标（归一化）">
                {selectedTask.bbox_x !== undefined
                  ? `x=${selectedTask.bbox_x.toFixed(3)}, y=${selectedTask.bbox_y?.toFixed(3)}, ` +
                    `w=${selectedTask.bbox_width?.toFixed(3)}, h=${selectedTask.bbox_height?.toFixed(3)}`
                  : '-'}
              </Descriptions.Item>
              <Descriptions.Item label="建议拍摄角度">
                {selectedTask.suggested_camera_angle !== undefined
                  ? `${selectedTask.suggested_camera_angle}°`
                  : '-'}
              </Descriptions.Item>
              <Descriptions.Item label="建议飞行高度">
                {selectedTask.flight_altitude_meters ? `${selectedTask.flight_altitude_meters} m` : '-'}
              </Descriptions.Item>
              <Descriptions.Item label="建议焦距">
                {selectedTask.suggested_focal_length || '-'}
              </Descriptions.Item>
              <Descriptions.Item label="截止日期">
                <span style={{ color: isOverdue(selectedTask) ? '#f5222d' : undefined }}>
                  {dayjs(selectedTask.deadline).format('YYYY-MM-DD HH:mm')}
                </span>
              </Descriptions.Item>
              <Descriptions.Item label="指派给">
                {selectedTask.assigned_to || '-'}
              </Descriptions.Item>
              <Descriptions.Item label="创建时间">
                {dayjs(selectedTask.created_at).format('YYYY-MM-DD HH:mm')}
              </Descriptions.Item>
              {selectedTask.notes && (
                <Descriptions.Item label="备注">{selectedTask.notes}</Descriptions.Item>
              )}
              {selectedTask.closed_at && (
                <>
                  <Descriptions.Item label="关闭时间">
                    {dayjs(selectedTask.closed_at).format('YYYY-MM-DD HH:mm')}
                  </Descriptions.Item>
                  <Descriptions.Item label="关闭人">
                    {selectedTask.closed_by || '-'}
                  </Descriptions.Item>
                  {selectedTask.closure_notes && (
                    <Descriptions.Item label="关闭备注">
                      {selectedTask.closure_notes}
                    </Descriptions.Item>
                  )}
                </>
              )}
            </Descriptions>

            <Divider orientation="left">关联信息</Divider>

            <Descriptions column={1} size="small" bordered>
              <Descriptions.Item label="风机">
                {selectedTask.turbine?.turbine_code || `-`}
                {selectedTask.turbine?.farm_name ? ` (${selectedTask.turbine.farm_name})` : ''}
              </Descriptions.Item>
              <Descriptions.Item label="叶片">
                {selectedTask.blade ? `#${selectedTask.blade.blade_number}` : '-'}
              </Descriptions.Item>
              <Descriptions.Item label="原图">
                {selectedTask.image_asset?.original_filename || '-'}
              </Descriptions.Item>
            </Descriptions>

            {selectedTask.image_asset && (
              <>
                <Divider orientation="left">原图预览</Divider>
                <Image
                  width="100%"
                  src={apiClient.getImageRawUrl(selectedTask.image_asset_id)}
                  alt={selectedTask.image_asset.original_filename}
                  style={{ maxHeight: 300, objectFit: 'contain' }}
                />
                {selectedTask.bbox_x !== undefined && selectedTask.image_asset.image_width && selectedTask.image_asset.image_height && (
                  <div style={{
                    position: 'relative',
                    width: '100%',
                    maxWidth: 400,
                    marginTop: 8,
                    aspectRatio: selectedTask.image_asset.image_width / selectedTask.image_asset.image_height,
                    border: '1px solid #ddd',
                    background: '#000',
                  }}>
                    <div style={{
                      position: 'absolute',
                      left: `${selectedTask.bbox_x * 100}%`,
                      top: `${(selectedTask.bbox_y || 0) * 100}%`,
                      width: `${(selectedTask.bbox_width || 0) * 100}%`,
                      height: `${(selectedTask.bbox_height || 0) * 100}%`,
                      border: `2px solid ${DEFECT_TYPE_COLORS[selectedTask.defect_type]}`,
                      background: `${DEFECT_TYPE_COLORS[selectedTask.defect_type]}22`,
                    }} />
                  </div>
                )}
              </>
            )}

            <Divider style={{ margin: '16px 0' }} />
            {selectedTask.task_status !== 'completed' && selectedTask.task_status !== 'cancelled' && (
              <Space>
                <Button type="primary" icon={<EditOutlined />} onClick={() => {
                  setDetailDrawerOpen(false)
                  handleEdit(selectedTask)
                }}>
                  编辑任务
                </Button>
                <Button icon={<CheckCircleOutlined />} onClick={() => {
                  setDetailDrawerOpen(false)
                  openCloseModal(selectedTask, 'complete')
                }}>
                  标记完成
                </Button>
                <Button danger icon={<CloseCircleOutlined />} onClick={() => {
                  setDetailDrawerOpen(false)
                  openCloseModal(selectedTask, 'cancel')
                }}>
                  取消任务
                </Button>
              </Space>
            )}
          </div>
        )}
      </Drawer>

      <Modal
        title="编辑复拍任务"
        open={editModalOpen}
        onCancel={() => setEditModalOpen(false)}
        footer={null}
        width={560}
        destroyOnClose
      >
        <Form form={editForm} layout="vertical" onFinish={handleEditSubmit}>
          <Row gutter={16}>
            <Col xs={24} sm={12}>
              <Form.Item name="task_status" label="任务状态">
                <Select>
                  <Option value="open">待执行</Option>
                  <Option value="in_progress">进行中</Option>
                </Select>
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item name="severity" label="严重度">
                <Select>
                  <Option value="low">低</Option>
                  <Option value="medium">中</Option>
                  <Option value="high">高</Option>
                  <Option value="critical">致命</Option>
                </Select>
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={16}>
            <Col xs={24} sm={12}>
              <Form.Item name="priority" label="优先级 (1-10)">
                <InputNumber min={1} max={10} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item name="deadline" label="截止日期">
                <DatePicker style={{ width: '100%' }} />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={16}>
            <Col xs={24} sm={12}>
              <Form.Item name="assigned_to" label="指派给">
                <Input placeholder="飞手姓名" />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item name="suggested_camera_angle" label="建议拍摄角度 (°)">
                <InputNumber min={-180} max={360} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item name="thermal_position_hint" label="热异常位置提示">
            <Input placeholder="例如：叶根区域 / 前缘侧" />
          </Form.Item>
          <Form.Item name="notes" label="备注">
            <TextArea rows={3} placeholder="补充说明" />
          </Form.Item>
          <div style={{ textAlign: 'right' }}>
            <Space>
              <Button onClick={() => setEditModalOpen(false)}>取消</Button>
              <Button type="primary" htmlType="submit">保存</Button>
            </Space>
          </div>
        </Form>
      </Modal>

      <Modal
        title={closeAction === 'complete' ? '标记任务完成' : '取消复拍任务'}
        open={closeModalOpen}
        onCancel={() => setCloseModalOpen(false)}
        footer={null}
        destroyOnClose
      >
        <Form form={closeForm} layout="vertical" onFinish={handleClose}>
          <Form.Item name="closed_by" label="操作人" rules={[{ required: true, message: '请输入操作人姓名' }]}>
            <Input placeholder="请输入您的姓名" />
          </Form.Item>
          <Form.Item name="closure_notes" label="备注">
            <TextArea rows={3} placeholder={closeAction === 'complete' ? '请输入复拍结果说明' : '请输入取消原因'} />
          </Form.Item>
          <div style={{ textAlign: 'right' }}>
            <Space>
              <Button onClick={() => setCloseModalOpen(false)}>取消</Button>
              <Button
                type={closeAction === 'complete' ? 'primary' : 'default'}
                danger={closeAction === 'cancel'}
                htmlType="submit"
              >
                {closeAction === 'complete' ? '确认完成' : '确认取消'}
              </Button>
            </Space>
          </div>
        </Form>
      </Modal>
    </div>
  )
}
