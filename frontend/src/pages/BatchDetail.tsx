import { useEffect, useState, useMemo } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import {
  Card, Row, Col, Descriptions, Tag, Button, Space, Tabs, List, Image,
  Empty, Progress, message, Spin, Select, Upload, Divider, Tooltip, Modal, Form, Input
} from 'antd'
import {
  ArrowLeftOutlined, PlayCircleOutlined, UploadOutlined,
  CheckCircleOutlined, ExclamationCircleOutlined, CloseCircleOutlined,
  PlusOutlined, EyeOutlined, ScanOutlined
} from '@ant-design/icons'
import dayjs from 'dayjs'
import { apiClient } from '../api/client'
import type { InspectionBatch, ImageAsset, Blade, InferenceStatus, ModelDetection, ReviewLabel, DefectType } from '../types'
import type { UploadFile } from 'antd'
import { getThumbnailBBoxStyle, clampNormalizedBBox, type NormalizedBBox } from '../utils/coordinates'
import { DEFECT_TYPE_COLORS, DEFECT_STATUS_COLORS } from '../types'

const { Option } = Select
const { TabPane } = Tabs

const THUMB_WIDTH = 140
const THUMB_HEIGHT = 100

const statusIconMap: Record<InferenceStatus, any> = {
  pending: <ExclamationCircleOutlined style={{ color: '#fa8c16' }} />,
  processing: <ScanOutlined spin style={{ color: '#1890ff' }} />,
  completed: <CheckCircleOutlined style={{ color: '#52c41a' }} />,
  failed: <CloseCircleOutlined style={{ color: '#f5222d' }} />,
}

const statusLabelMap: Record<InferenceStatus, string> = {
  pending: '待推理',
  processing: '推理中',
  completed: '已完成',
  failed: '失败',
}

interface ThumbBBox {
  bbox: NormalizedBBox
  defectType: DefectType
  source: 'model' | 'manual'
  isConfirmed: boolean
}

function collectImageBBoxes(img: ImageAsset): ThumbBBox[] {
  const result: ThumbBBox[] = []
  if (img.detections && img.detections.length > 0) {
    img.detections.forEach((det: ModelDetection) => {
      const clamped = clampNormalizedBBox({
        x: det.bbox_x,
        y: det.bbox_y,
        width: det.bbox_width,
        height: det.bbox_height,
      })
      result.push({
        bbox: clamped,
        defectType: det.defect_type,
        source: 'model',
        isConfirmed: !!det.review_label && det.review_label.defect_status === 'confirmed_defect',
      })
    })
  }
  if (img.reviews && img.reviews.length > 0) {
    img.reviews.forEach((rev: ReviewLabel) => {
      if (rev.bbox_x !== undefined && rev.is_manual_annotation) {
        const clamped = clampNormalizedBBox({
          x: rev.bbox_x,
          y: rev.bbox_y,
          width: rev.bbox_width!,
          height: rev.bbox_height!,
        })
        result.push({
          bbox: clamped,
          defectType: rev.defect_type,
          source: 'manual',
          isConfirmed: rev.defect_status === 'confirmed_defect',
        })
      }
    })
  }
  return result
}

export default function BatchDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [loading, setLoading] = useState(false)
  const [batch, setBatch] = useState<InspectionBatch | null>(null)
  const [images, setImages] = useState<ImageAsset[]>([])
  const [blades, setBlades] = useState<Blade[]>([])
  const [activeBlade, setActiveBlade] = useState<number | null>(null)
  const [uploadModalOpen, setUploadModalOpen] = useState(false)
  const [uploadFiles, setUploadFiles] = useState<UploadFile[]>([])
  const [uploading, setUploading] = useState(false)
  const [uploadForm] = Form.useForm()
  const [showBBoxes, setShowBBoxes] = useState(true)

  useEffect(() => {
    if (id) loadData(Number(id))
  }, [id])

  const loadData = async (batchId: number) => {
    setLoading(true)
    try {
      const [batchData, imgRes] = await Promise.all([
        apiClient.getBatch(batchId),
        apiClient.listBatchImages(batchId, undefined, undefined, 0, 1000),
      ])
      setBatch(batchData)
      setImages(imgRes.items || [])

      if (batchData.turbine_id) {
        try {
          const bladeRes = await apiClient.listBlades(batchData.turbine_id)
          setBlades(bladeRes)
          if (bladeRes.length > 0 && activeBlade === null) {
            setActiveBlade(bladeRes[0].id)
          }
        } catch (e) { }
      }
    } finally {
      setLoading(false)
    }
  }

  const handleTriggerInference = async () => {
    if (!batch) return
    try {
      const result = await apiClient.triggerBatchInference(batch.id)
      message.success(`已提交 ${result.queued_tasks} 个推理任务到队列`)
      setTimeout(() => loadData(batch.id), 2000)
    } catch (e: any) {
      message.error(e?.response?.data?.detail || '触发失败')
    }
  }

  const handleUpload = async () => {
    if (!batch) return
    const values = await uploadForm.validateFields()
    if (uploadFiles.length === 0) {
      message.warning('请选择图片')
      return
    }
    setUploading(true)
    try {
      const files = uploadFiles.map(f => f.originFileObj!).filter(Boolean)
      const result = await apiClient.uploadBatchImages(
        batch.id, files, values.blade_number, values.surface_type, true
      )
      message.success(`上传成功：新增${result.uploaded_images}张，重复${result.duplicate_images}张`)
      setUploadModalOpen(false)
      setUploadFiles([])
      uploadForm.resetFields()
      loadData(batch.id)
    } catch (e: any) {
      message.error(e?.response?.data?.detail || '上传失败')
    } finally {
      setUploading(false)
    }
  }

  const renderThumbnailBBoxes = (img: ImageAsset) => {
    if (!showBBoxes) return null
    const bboxes = collectImageBBoxes(img)
    if (bboxes.length === 0) return null

    return (
      <>
        {bboxes.map((b, i) => {
          const style = getThumbnailBBoxStyle(b.bbox, THUMB_WIDTH, THUMB_HEIGHT, img.image_width || 800, img.image_height || 600)
          const color = DEFECT_TYPE_COLORS[b.defectType] || '#f5222d'
          return (
            <div
              key={i}
              style={{
                position: 'absolute',
                ...style,
                border: `2px solid ${color}`,
                background: b.isConfirmed ? `${color}44` : `${color}22`,
                boxShadow: b.source === 'manual' ? `0 0 4px ${color}` : undefined,
                borderRadius: 2,
                pointerEvents: 'none',
              }}
            />
          )
        })}
      </>
    )
  }

  const renderBladeUnfoldedView = (bladeId: number) => {
    const bladeImages = images
      .filter(img => img.blade_id === bladeId)
      .sort((a, b) => a.seq_number - b.seq_number)

    if (bladeImages.length === 0) {
      return <Empty description="该叶片暂无巡检图片" style={{ padding: 48 }} />
    }

    const totalDefects = bladeImages.reduce((acc, img) => acc + (img.detections?.length || 0), 0)
    const totalReviewed = bladeImages.reduce((acc, img) => acc + (img.reviews?.length || 0), 0)

    const statusCounts: Record<InferenceStatus, number> = {
      pending: bladeImages.filter(i => i.inference_status === 'pending').length,
      processing: bladeImages.filter(i => i.inference_status === 'processing').length,
      completed: bladeImages.filter(i => i.inference_status === 'completed').length,
      failed: bladeImages.filter(i => i.inference_status === 'failed').length,
    }

    return (
      <div>
        <Row gutter={12} style={{ marginBottom: 16 }}>
          <Col span={6}>
            <Card size="small" style={{ textAlign: 'center' }}>
              <div style={{ fontSize: 20, fontWeight: 600, color: '#1890ff' }}>{bladeImages.length}</div>
              <div style={{ fontSize: 12, color: '#666' }}>总图片</div>
            </Card>
          </Col>
          <Col span={6}>
            <Card size="small" style={{ textAlign: 'center' }}>
              <div style={{ fontSize: 20, fontWeight: 600, color: '#52c41a' }}>{statusCounts.completed}</div>
              <div style={{ fontSize: 12, color: '#666' }}>已推理</div>
            </Card>
          </Col>
          <Col span={6}>
            <Card size="small" style={{ textAlign: 'center' }}>
              <div style={{ fontSize: 20, fontWeight: 600, color: '#f5222d' }}>{totalDefects}</div>
              <div style={{ fontSize: 12, color: '#666' }}>缺陷检测</div>
            </Card>
          </Col>
          <Col span={6}>
            <Card size="small" style={{ textAlign: 'center' }}>
              <div style={{ fontSize: 20, fontWeight: 600, color: '#fa8c16' }}>{totalReviewed}</div>
              <div style={{ fontSize: 12, color: '#666' }}>已复核</div>
            </Card>
          </Col>
        </Row>

        <Divider orientation="left" style={{ margin: '8px 0 16px' }}>
          <Space>
            <span>叶片展开图 ({bladeImages.length} 张)</span>
            <Tag.CheckableTag checked={showBBoxes} onChange={setShowBBoxes}>
              {showBBoxes ? '隐藏' : '显示'}标注框
            </Tag.CheckableTag>
          </Space>
        </Divider>

        <div style={{
          display: 'flex',
          flexWrap: 'wrap',
          gap: 12,
          padding: 16,
          background: '#fafafa',
          borderRadius: 8,
          border: '1px dashed #d9d9d9',
        }}>
          {bladeImages.map(img => {
            const hasDefects = (img.detections?.length || 0) > 0
            const hasReviews = (img.reviews?.length || 0) > 0
            const hasConfirmedDefect = img.detections?.some(d => d.review_label?.defect_status === 'confirmed_defect') ||
              img.reviews?.some(r => r.defect_status === 'confirmed_defect')
            const hasFalsePositive = img.detections?.some(d => d.review_label?.defect_status === 'false_positive')
            const hasNeedsReshoot = img.reviews?.some(r => r.defect_status === 'needs_reshoot')

            let borderColor = '#d9d9d9'
            if (hasConfirmedDefect) borderColor = '#f5222d'
            else if (hasNeedsReshoot) borderColor = '#fa8c16'
            else if (hasFalsePositive) borderColor = '#8c8c8c'
            else if (hasDefects) borderColor = '#ff7a45'
            else if (hasReviews) borderColor = '#52c41a'

            return (
              <Tooltip
                key={img.id}
                title={
                  <div style={{ fontSize: 12 }}>
                    <div style={{ fontWeight: 600, marginBottom: 4 }}>{img.original_filename}</div>
                    <div>推理状态: {statusLabelMap[img.inference_status]}</div>
                    <div>检测缺陷: {img.detections?.length || 0}</div>
                    <div>已复核: {img.reviews?.length || 0}</div>
                    <div>原尺寸: {img.image_width || '?'} × {img.image_height || '?'}</div>
                    <div style={{ marginTop: 4, color: '#ffccc7' }}>点击进入标注页</div>
                  </div>
                }
              >
                <div
                  onClick={() => navigate(`/review?imageId=${img.id}`)}
                  style={{
                    position: 'relative',
                    width: THUMB_WIDTH,
                    height: THUMB_HEIGHT,
                    border: `2px solid ${borderColor}`,
                    borderRadius: 4,
                    overflow: 'hidden',
                    cursor: 'pointer',
                    background: '#fff',
                    transition: 'transform 0.2s',
                  }}
                  onMouseEnter={(e) => { e.currentTarget.style.transform = 'scale(1.05)' }}
                  onMouseLeave={(e) => { e.currentTarget.style.transform = 'scale(1)' }}
                >
                  <div style={{
                    position: 'absolute', top: 4, left: 4, zIndex: 10,
                    display: 'flex', gap: 2,
                  }}>
                    {statusIconMap[img.inference_status]}
                  </div>
                  <div style={{
                    position: 'absolute', top: 4, right: 4, zIndex: 10,
                    display: 'flex', gap: 4,
                  }}>
                    {hasDefects && (
                      <Tag color="red" style={{ margin: 0, padding: '0 4px', fontSize: 10 }}>
                        {img.detections?.length}
                      </Tag>
                    )}
                    {hasReviews && (
                      <CheckCircleOutlined style={{ color: '#52c41a', fontSize: 14 }} />
                    )}
                  </div>
                  <img
                    src={apiClient.getImageThumbUrl(img.id)}
                    alt={img.original_filename}
                    style={{
                      width: '100%',
                      height: '100%',
                      objectFit: 'cover',
                      display: 'block',
                    }}
                    onError={(e) => {
                      (e.target as HTMLImageElement).src = 'data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" width="140" height="100"><rect fill="%23f0f0f0" width="140" height="100"/><text fill="%23999" x="70" y="50" text-anchor="middle" font-size="12">No Preview</text></svg>'
                    }}
                  />
                  {renderThumbnailBBoxes(img)}
                  <div style={{
                    position: 'absolute', bottom: 0, left: 0, right: 0,
                    background: 'rgba(0,0,0,0.6)', color: '#fff',
                    padding: '2px 4px', fontSize: 10, overflow: 'hidden',
                    whiteSpace: 'nowrap', textOverflow: 'ellipsis',
                  }}>
                    #{img.seq_number + 1}
                  </div>
                </div>
              </Tooltip>
            )
          })}
        </div>
      </div>
    )
  }

  if (loading && !batch) {
    return <div style={{ textAlign: 'center', padding: 100 }}><Spin size="large" /></div>
  }

  if (!batch) {
    return <Empty description="批次不存在" />
  }

  return (
    <div>
      <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div>
          <Button icon={<ArrowLeftOutlined />} onClick={() => navigate('/batches')} style={{ marginRight: 12 }}>
            返回列表
          </Button>
          <span style={{ fontSize: 20, fontWeight: 600 }}>批次详情: {batch.batch_code}</span>
        </div>
        <Space>
          <Button icon={<UploadOutlined />} onClick={() => setUploadModalOpen(true)}>
            上传图片
          </Button>
          <Button
            type="primary"
            icon={<PlayCircleOutlined />}
            onClick={handleTriggerInference}
          >
            批量推理
          </Button>
        </Space>
      </div>

      <Card style={{ marginBottom: 16 }}>
        <Descriptions column={4} size="small">
          <Descriptions.Item label="风机编号">
            <Tag color="blue">{batch.turbine?.turbine_code || `#${batch.turbine_id}`}</Tag>
          </Descriptions.Item>
          <Descriptions.Item label="风场">{batch.turbine?.farm_name || '-'}</Descriptions.Item>
          <Descriptions.Item label="巡检日期">{dayjs(batch.inspection_date).format('YYYY-MM-DD')}</Descriptions.Item>
          <Descriptions.Item label="巡检员">{batch.inspector_name || '-'}</Descriptions.Item>
          <Descriptions.Item label="天气">{batch.weather_condition || '-'}</Descriptions.Item>
          <Descriptions.Item label="图片总数">{batch.total_images}</Descriptions.Item>
          <Descriptions.Item label="已处理">
            <Progress
              percent={batch.total_images > 0 ? Math.round((batch.processed_images / batch.total_images) * 100) : 0}
              size="small"
              style={{ width: 120, margin: 0 }}
            />
          </Descriptions.Item>
          <Descriptions.Item label="创建时间">{dayjs(batch.created_at).format('YYYY-MM-DD HH:mm')}</Descriptions.Item>
        </Descriptions>
        {batch.notes && (
          <div style={{ marginTop: 8, padding: 8, background: '#fafafa', borderRadius: 4 }}>
            <span style={{ color: '#666' }}>备注: </span>{batch.notes}
          </div>
        )}
      </Card>

      <Card
        title="叶片巡检视图"
        tabBarExtraContent={
          <Select
            placeholder="选择叶片"
            style={{ width: 200 }}
            value={activeBlade}
            onChange={setActiveBlade}
            allowClear
          >
            {blades.map(b => (
              <Option key={b.id} value={b.id}>
                叶片 {b.blade_number} {b.blade_serial ? `(${b.blade_serial})` : ''}
              </Option>
            ))}
          </Select>
        }
      >
        {blades.length === 0 ? (
          <Empty description="暂无叶片数据，请先上传图片以创建叶片" style={{ padding: 48 }} />
        ) : activeBlade ? (
          renderBladeUnfoldedView(activeBlade)
        ) : (
          <div>
            <Row gutter={[16, 16]}>
              {blades.map(blade => {
                const bladeImgs = images.filter(i => i.blade_id === blade.id)
                return (
                  <Col xs={24} md={8} key={blade.id}>
                    <Card
                      hoverable
                      title={`叶片 ${blade.blade_number}`}
                      extra={<span style={{ fontSize: 12, color: '#666' }}>{bladeImgs.length} 张</span>}
                      onClick={() => setActiveBlade(blade.id)}
                    >
                      {bladeImgs.length > 0 ? (
                        <div style={{
                          display: 'grid',
                          gridTemplateColumns: 'repeat(5, 1fr)',
                          gap: 4,
                        }}>
                          {bladeImgs.slice(0, 10).map(img => (
                            <img
                              key={img.id}
                              src={apiClient.getImageThumbUrl(img.id)}
                              style={{ width: '100%', aspectRatio: 1, objectFit: 'cover', borderRadius: 2 }}
                              onError={(e) => {
                                (e.target as HTMLImageElement).style.display = 'none'
                              }}
                            />
                          ))}
                        </div>
                      ) : (
                        <Empty description="暂无图片" style={{ padding: 16 }} />
                      )}
                    </Card>
                  </Col>
                )
              })}
            </Row>
          </div>
        )}
      </Card>

      <Modal
        title="上传图片"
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
                rules={[{ required: true }]}
              >
                <Select>
                  <Option value="1">叶片 1</Option>
                  <Option value="2">叶片 2</Option>
                  <Option value="3">叶片 3</Option>
                  <Option value="A">叶片 A</Option>
                  <Option value="B">叶片 B</Option>
                  <Option value="C">叶片 C</Option>
                </Select>
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="surface_type" label="叶面类型">
                <Select>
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
          <Form.Item label="选择红外图片">
            <Upload
              multiple
              listType="picture-card"
              fileList={uploadFiles}
              beforeUpload={() => false}
              onChange={({ fileList }) => setUploadFiles(fileList)}
              accept="image/*"
            >
              <PlusOutlined />
              <div style={{ marginTop: 8 }}>选择图片</div>
            </Upload>
            <div style={{ fontSize: 12, color: '#666', marginTop: 4 }}>
              已选 {uploadFiles.length} 张
            </div>
          </Form.Item>
          <div style={{ textAlign: 'right' }}>
            <Space>
              <Button onClick={() => setUploadModalOpen(false)}>取消</Button>
              <Button type="primary" htmlType="submit" loading={uploading}>上传并推理</Button>
            </Space>
          </div>
        </Form>
      </Modal>
    </div>
  )
}
