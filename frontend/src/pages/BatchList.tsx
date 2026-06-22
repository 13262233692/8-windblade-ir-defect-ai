import { useState, useEffect } from 'react'
import {
  Card, Table, Button, Space, Tag, Modal, Form, Input, DatePicker,
  Select, Upload, message, Descriptions, Row, Col, Progress, Divider
} from 'antd'
import {
  PlusOutlined, UploadOutlined, PlayCircleOutlined,
  EyeOutlined, FileImageOutlined
} from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import type { UploadFile } from 'antd'
import dayjs from 'dayjs'
import { apiClient } from '../api/client'
import type { InspectionBatch, Turbine, Blade, ImageAsset, InferenceStatus } from '../types'
import { DEFECT_STATUS_LABELS, DEFECT_STATUS_COLORS } from '../types'

const { RangePicker } = DatePicker
const { Option } = Select

export default function BatchList() {
  const navigate = useNavigate()
  const [loading, setLoading] = useState(false)
  const [batches, setBatches] = useState<InspectionBatch[]>([])
  const [turbines, setTurbines] = useState<Turbine[]>([])
  const [blades, setBlades] = useState<Blade[]>([])
  const [createModalOpen, setCreateModalOpen] = useState(false)
  const [uploadModalOpen, setUploadModalOpen] = useState(false)
  const [selectedBatch, setSelectedBatch] = useState<InspectionBatch | null>(null)
  const [uploadFiles, setUploadFiles] = useState<UploadFile[]>([])
  const [uploading, setUploading] = useState(false)
  const [form] = Form.useForm()
  const [uploadForm] = Form.useForm()
  const [batchImages, setBatchImages] = useState<ImageAsset[]>([])
  const [imageLoading, setImageLoading] = useState(false)

  useEffect(() => { loadData() }, [])

  const loadData = async () => {
    setLoading(true)
    try {
      const [batchRes, turbineRes] = await Promise.all([
        apiClient.listBatches(),
        apiClient.listTurbines(),
      ])
      setBatches(batchRes.items || [])
      setTurbines(turbineRes.items || [])
    } finally {
      setLoading(false)
    }
  }

  const handleCreateBatch = async (values: any) => {
    try {
      let turbineId = values.turbine_id
      if (!turbineId && values.turbine_code) {
        const existing = turbines.find(t => t.turbine_code === values.turbine_code)
        if (existing) {
          turbineId = existing.id
        } else {
          const newTurbine = await apiClient.createTurbine({
            turbine_code: values.turbine_code,
            farm_name: values.farm_name || '海上风电场',
          })
          turbineId = newTurbine.id
          setTurbines([...turbines, newTurbine])
        }
      }

      const batch = await apiClient.createBatch({
        batch_code: values.batch_code,
        turbine_id: turbineId,
        inspection_date: values.inspection_date.toISOString(),
        inspector_name: values.inspector_name,
        weather_condition: values.weather_condition,
        notes: values.notes,
      })
      message.success('批次创建成功')
      setCreateModalOpen(false)
      form.resetFields()
      await loadData()
      navigate(`/batches/${batch.id}`)
    } catch (e: any) {
      message.error(e?.response?.data?.detail || '创建失败')
    }
  }

  const handleUpload = async () => {
    if (!selectedBatch) return
    const values = await uploadForm.validateFields()
    if (uploadFiles.length === 0) {
      message.warning('请选择要上传的图片')
      return
    }

    setUploading(true)
    try {
      const files = uploadFiles.map(f => f.originFileObj!).filter(Boolean)
      const result = await apiClient.uploadBatchImages(
        selectedBatch.id,
        files,
        values.blade_number,
        values.surface_type,
        true
      )
      message.success(
        `上传完成: 新增 ${result.uploaded_images} 张, 重复 ${result.duplicate_images} 张, 已排队推理 ${result.queued_for_inference} 张`
      )
      setUploadModalOpen(false)
      setUploadFiles([])
      uploadForm.resetFields()
      await loadData()
    } catch (e: any) {
      message.error(e?.response?.data?.detail || '上传失败')
    } finally {
      setUploading(false)
    }
  }

  const handleTriggerInference = async (batch: InspectionBatch) => {
    try {
      const result = await apiClient.triggerBatchInference(batch.id)
      message.success(`已提交 ${result.queued_tasks} 个推理任务`)
      await loadData()
    } catch (e: any) {
      message.error(e?.response?.data?.detail || '触发推理失败')
    }
  }

  const columns = [
    {
      title: '批次编号',
      dataIndex: 'batch_code',
      key: 'batch_code',
      render: (v: string, r: InspectionBatch) => (
        <a onClick={() => navigate(`/batches/${r.id}`)} style={{ fontWeight: 500 }}>
          {v}
        </a>
      ),
    },
    {
      title: '风机编号',
      dataIndex: ['turbine', 'turbine_code'],
      key: 'turbine_code',
      render: (v: string, r: InspectionBatch) => v || `#${r.turbine_id}`,
    },
    {
      title: '风场',
      dataIndex: ['turbine', 'farm_name'],
      key: 'farm_name',
    },
    {
      title: '巡检日期',
      dataIndex: 'inspection_date',
      key: 'inspection_date',
      render: (v: string) => dayjs(v).format('YYYY-MM-DD'),
      sorter: (a: InspectionBatch, b: InspectionBatch) =>
        dayjs(a.inspection_date).valueOf() - dayjs(b.inspection_date).valueOf(),
    },
    {
      title: '巡检员',
      dataIndex: 'inspector_name',
      key: 'inspector_name',
    },
    {
      title: '图片处理进度',
      key: 'progress',
      render: (_: any, r: InspectionBatch) => {
        const pct = r.total_images > 0 ? Math.round((r.processed_images / r.total_images) * 100) : 0
        return (
          <div style={{ minWidth: 120 }}>
            <Progress
              percent={pct}
              size="small"
              format={() => `${r.processed_images}/${r.total_images}`}
            />
          </div>
        )
      },
    },
    {
      title: '状态',
      key: 'status',
      dataIndex: 'status',
      render: (v: string) => {
        const color = v === 'completed' ? 'green' : v === 'uploading' ? 'blue' : v === 'processing' ? 'orange' : 'default'
        return <Tag color={color}>{v}</Tag>
      },
    },
    {
      title: '操作',
      key: 'action',
      width: 220,
      render: (_: any, r: InspectionBatch) => (
        <Space size="small">
          <Button
            type="link"
            size="small"
            icon={<EyeOutlined />}
            onClick={() => navigate(`/batches/${r.id}`)}
          >查看</Button>
          <Button
            type="link"
            size="small"
            icon={<UploadOutlined />}
            onClick={() => { setSelectedBatch(r); setUploadModalOpen(true) }}
          >上传</Button>
          <Button
            type="link"
            size="small"
            icon={<PlayCircleOutlined />}
            onClick={() => handleTriggerInference(r)}
          >推理</Button>
        </Space>
      ),
    },
  ]

  return (
    <div>
      <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between' }}>
        <div style={{ fontSize: 20, fontWeight: 600 }}>巡检批次管理</div>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateModalOpen(true)}>
          新建批次
        </Button>
      </div>

      <Card bordered={false}>
        <Table
          rowKey="id"
          loading={loading}
          columns={columns}
          dataSource={batches}
          pagination={{ pageSize: 10, showSizeChanger: true }}
        />
      </Card>

      <Modal
        title="新建巡检批次"
        open={createModalOpen}
        onCancel={() => setCreateModalOpen(false)}
        footer={null}
        width={560}
      >
        <Form form={form} layout="vertical" onFinish={handleCreateBatch}>
          <Row gutter={16}>
            <Col span={12}>
              <Form.Item
                name="batch_code"
                label="批次编号"
                rules={[{ required: true, message: '请输入批次编号' }]}
              >
                <Input placeholder="如: BATCH-20260622-001" />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item
                name="inspection_date"
                label="巡检日期"
                rules={[{ required: true, message: '请选择巡检日期' }]}
              >
                <DatePicker style={{ width: '100%' }} />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={16}>
            <Col span={12}>
              <Form.Item
                name="turbine_code"
                label="风机编号"
                rules={[{ required: true, message: '请输入风机编号' }]}
                extra="新编号将自动创建风机"
              >
                <Input placeholder="如: WT-A01" />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="farm_name" label="风场名称">
                <Input placeholder="如: 东海风电场" />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={16}>
            <Col span={12}>
              <Form.Item name="inspector_name" label="巡检员">
                <Input placeholder="如: 张三" />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="weather_condition" label="天气状况">
                <Select placeholder="选择天气">
                  <Option value="晴朗">晴朗</Option>
                  <Option value="多云">多云</Option>
                  <Option value="阴天">阴天</Option>
                  <Option value="小雨">小雨</Option>
                  <Option value="大风">大风</Option>
                </Select>
              </Form.Item>
            </Col>
          </Row>
          <Form.Item name="notes" label="备注">
            <Input.TextArea rows={3} placeholder="巡检备注信息" />
          </Form.Item>
          <div style={{ textAlign: 'right' }}>
            <Space>
              <Button onClick={() => setCreateModalOpen(false)}>取消</Button>
              <Button type="primary" htmlType="submit">创建</Button>
            </Space>
          </div>
        </Form>
      </Modal>

      <Modal
        title={`上传图片 - ${selectedBatch?.batch_code || ''}`}
        open={uploadModalOpen}
        onCancel={() => setUploadModalOpen(false)}
        footer={null}
        width={640}
        destroyOnClose
      >
        <Form form={uploadForm} layout="vertical" onFinish={handleUpload}>
          <Row gutter={16}>
            <Col span={12}>
              <Form.Item
                name="blade_number"
                label="叶片编号"
                rules={[{ required: true, message: '请输入叶片编号' }]}
              >
                <Select placeholder="选择叶片">
                  <Option value="1">叶片 1 (前缘)</Option>
                  <Option value="2">叶片 2 (中间)</Option>
                  <Option value="3">叶片 3 (后缘)</Option>
                  <Option value="A">叶片 A</Option>
                  <Option value="B">叶片 B</Option>
                  <Option value="C">叶片 C</Option>
                </Select>
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="surface_type" label="叶面类型">
                <Select placeholder="叶面类型">
                  <Option value="pressure">压力面</Option>
                  <Option value="suction">吸力面</Option>
                  <Option value="leading_edge">前缘</Option>
                  <Option value="trailing_edge">后缘</Option>
                  <Option value="root">叶根</Option>
                  <Option value="tip">叶尖</Option>
                </Select>
              </Form.Item>
            </Col>
          </Row>
          <Form.Item label="红外图片">
            <Upload
              multiple
              listType="picture-card"
              fileList={uploadFiles}
              beforeUpload={() => false}
              onChange={({ fileList }) => setUploadFiles(fileList)}
              accept="image/*"
            >
              <div>
                <PlusOutlined />
                <div style={{ marginTop: 8 }}>选择图片</div>
              </div>
            </Upload>
            <div style={{ fontSize: 12, color: '#666', marginTop: 8 }}>
              已选择 {uploadFiles.length} 张图片，支持 JPG/PNG/TIFF 格式
            </div>
          </Form.Item>
          <div style={{ textAlign: 'right' }}>
            <Space>
              <Button onClick={() => setUploadModalOpen(false)}>取消</Button>
              <Button type="primary" htmlType="submit" loading={uploading} icon={<UploadOutlined />}>
                上传并开始推理
              </Button>
            </Space>
          </div>
        </Form>
      </Modal>
    </div>
  )
}
