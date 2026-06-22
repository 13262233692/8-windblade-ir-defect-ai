import { useEffect, useRef, useState, useCallback } from 'react'
import { useSearchParams, useNavigate } from 'react-router-dom'
import {
  Card, Row, Col, Button, Space, Tag, List, Modal, Form, Input,
  Select, message, Spin, Empty, Descriptions, Divider, Tooltip, Popconfirm, Radio, InputNumber, Slider
} from 'antd'
import {
  ArrowLeftOutlined, PlusOutlined, CheckCircleOutlined,
  CloseCircleOutlined, RetweetOutlined, DeleteOutlined,
  EditOutlined, ReloadOutlined, PlayCircleOutlined
} from '@ant-design/icons'
import type { RadioChangeEvent } from 'antd'
import { apiClient } from '../api/client'
import type {
  ImageAsset, ModelDetection, ReviewLabel, DefectType, DefectStatus
} from '../types'
import {
  DEFECT_TYPE_LABELS, DEFECT_TYPE_COLORS,
  DEFECT_STATUS_LABELS, DEFECT_STATUS_COLORS
} from '../types'
import {
  useCoordinateSystem,
  type NormalizedBBox,
  type RotationAngle,
  clampNormalizedBBox,
} from '../utils/coordinates'

const { Option } = Select
const { TextArea } = Input
const { Checkbox } = Form

interface BBoxWithId {
  id: string
  x: number
  y: number
  width: number
  height: number
  defectType: DefectType
  source: 'model' | 'manual'
  sourceId?: number
  confidence?: number
  thermalScore?: number
  reviewStatus?: DefectStatus
}

export default function ImageReview() {
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const imageId = Number(searchParams.get('imageId'))

  const [loading, setLoading] = useState(false)
  const [imageData, setImageData] = useState<ImageAsset | null>(null)
  const [bboxes, setBboxes] = useState<BBoxWithId[]>([])
  const [selectedBbox, setSelectedBbox] = useState<string | null>(null)
  const [isDrawing, setIsDrawing] = useState(false)
  const [drawStartPixel, setDrawStartPixel] = useState<{ x: number; y: number } | null>(null)
  const [tempBbox, setTempBbox] = useState<NormalizedBBox | null>(null)
  const [currentDefectType, setCurrentDefectType] = useState<DefectType>('debonding')

  const [reviewModalOpen, setReviewModalOpen] = useState(false)
  const [editingBbox, setEditingBbox] = useState<BBoxWithId | null>(null)
  const [reviewForm] = Form.useForm()

  const [runModalOpen, setRunModalOpen] = useState(false)
  const [forceFailure, setForceFailure] = useState(false)
  const [seedValue, setSeedValue] = useState<number | null>(null)
  const [running, setRunning] = useState(false)

  const [showModelBoxes, setShowModelBoxes] = useState(true)
  const [showManualBoxes, setShowManualBoxes] = useState(true)

  const [rotation, setRotation] = useState<RotationAngle>(0)

  const containerRef = useRef<HTMLDivElement>(null)
  const imgRef = useRef<HTMLImageElement>(null)

  const [containerSize, setContainerSize] = useState({ w: 0, h: 0 })
  const [naturalSize, setNaturalSize] = useState({ w: 0, h: 0 })

  const coords = useCoordinateSystem(
    naturalSize.w,
    naturalSize.h,
    containerSize.w,
    containerSize.h,
    'contain',
    rotation
  )

  const loadImageData = useCallback(async (id: number) => {
    setLoading(true)
    try {
      const data = await apiClient.getImageDetail(id)
      setImageData(data)

      const allBoxes: BBoxWithId[] = []

      if (data.detections) {
        data.detections.forEach((det: ModelDetection) => {
          const clamped = clampNormalizedBBox({
            x: det.bbox_x,
            y: det.bbox_y,
            width: det.bbox_width,
            height: det.bbox_height,
          })
          allBoxes.push({
            id: `det_${det.id}`,
            x: clamped.x,
            y: clamped.y,
            width: clamped.width,
            height: clamped.height,
            defectType: det.defect_type,
            source: 'model',
            sourceId: det.id,
            confidence: det.confidence,
            thermalScore: det.thermal_anomaly_score,
            reviewStatus: det.review_label?.defect_status,
          })
        })
      }

      if (data.reviews) {
        data.reviews.forEach((rev: ReviewLabel) => {
          if (rev.bbox_x !== undefined && rev.is_manual_annotation) {
            const clamped = clampNormalizedBBox({
              x: rev.bbox_x,
              y: rev.bbox_y,
              width: rev.bbox_width!,
              height: rev.bbox_height!,
            })
            allBoxes.push({
              id: `rev_${rev.id}`,
              x: clamped.x,
              y: clamped.y,
              width: clamped.width,
              height: clamped.height,
              defectType: rev.defect_type,
              source: 'manual',
              sourceId: rev.id,
              reviewStatus: rev.defect_status,
              thermalScore: rev.thermal_anomaly_score,
            })
          }
        })
      }

      setBboxes(allBoxes)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (imageId) loadImageData(imageId)
  }, [imageId, loadImageData])

  useEffect(() => {
    if (!containerRef.current) return
    const el = containerRef.current
    const updateSize = () => {
      setContainerSize({ w: el.clientWidth, h: el.clientHeight })
    }
    updateSize()
    const ro = new ResizeObserver(updateSize)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  const handleImgLoad = () => {
    if (imgRef.current) {
      setNaturalSize({
        w: imgRef.current.naturalWidth,
        h: imgRef.current.naturalHeight,
      })
      setContainerSize({
        w: imgRef.current.clientWidth || containerRef.current?.clientWidth || 0,
        h: imgRef.current.clientHeight || containerRef.current?.clientHeight || 0,
      })
    }
  }

  const toContainerPixels = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!containerRef.current) return { x: 0, y: 0 }
    const rect = containerRef.current.getBoundingClientRect()
    return {
      x: e.clientX - rect.left,
      y: e.clientY - rect.top,
    }
  }

  const handleMouseDown = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!isDrawing || !containerRef.current) return
    const p = toContainerPixels(e)
    setDrawStartPixel(p)
    setTempBbox({ x: 0, y: 0, width: 0, height: 0 })
  }

  const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!isDrawing || !drawStartPixel || !containerRef.current || !coords.hasValidSize) return
    const p = toContainerPixels(e)
    const nb = coords.pixelBBoxToNormalized(drawStartPixel.x, drawStartPixel.y, p.x, p.y)
    setTempBbox(nb)
  }

  const handleMouseUp = async () => {
    if (!isDrawing || !tempBbox) {
      setDrawStartPixel(null)
      setTempBbox(null)
      return
    }

    if (tempBbox.width > 0.01 && tempBbox.height > 0.01) {
      try {
        const result = await apiClient.createReview({
          image_id: imageId,
          defect_type: currentDefectType,
          defect_status: 'pending_review',
          is_manual_annotation: true,
          overrides_detection: false,
          bbox_x: tempBbox.x,
          bbox_y: tempBbox.y,
          bbox_width: tempBbox.width,
          bbox_height: tempBbox.height,
          reviewer_name: '标注员',
        })
        message.success('已添加人工标注')
        loadImageData(imageId)
      } catch (e: any) {
        message.error(e?.response?.data?.detail || '添加失败')
      }
    }

    setIsDrawing(false)
    setDrawStartPixel(null)
    setTempBbox(null)
  }

  const openReviewModal = (bbox: BBoxWithId) => {
    setEditingBbox(bbox)
    reviewForm.setFieldsValue({
      defect_type: bbox.defectType,
      defect_status: bbox.reviewStatus || 'pending_review',
      reviewer_name: '标注员',
      reviewer_notes: '',
      thermal_anomaly_score: bbox.thermalScore,
    })
    setReviewModalOpen(true)
  }

  const handleReviewSubmit = async (values: any) => {
    if (!editingBbox) return

    try {
      if (editingBbox.source === 'model') {
        const existingReview = imageData?.reviews?.find(
          r => r.detection_id === editingBbox.sourceId
        )

        if (existingReview) {
          await apiClient.updateReview(existingReview.id, {
            ...values,
            overrides_detection: true,
          })
        } else {
          await apiClient.createReview({
            image_id: imageId,
            detection_id: editingBbox.sourceId,
            ...values,
            bbox_x: editingBbox.x,
            bbox_y: editingBbox.y,
            bbox_width: editingBbox.width,
            bbox_height: editingBbox.height,
            thermal_anomaly_score: values.thermal_anomaly_score || editingBbox.thermalScore,
            overrides_detection: true,
          })
        }
      } else if (editingBbox.source === 'manual' && editingBbox.sourceId) {
        await apiClient.updateReview(editingBbox.sourceId, values)
      }

      message.success('复核结果已保存')
      setReviewModalOpen(false)
      loadImageData(imageId)
    } catch (e: any) {
      message.error(e?.response?.data?.detail || '保存失败')
    }
  }

  const handleQuickReview = async (bbox: BBoxWithId, status: DefectStatus) => {
    try {
      if (bbox.source === 'model') {
        const existingReview = imageData?.reviews?.find(
          r => r.detection_id === bbox.sourceId
        )
        if (existingReview) {
          await apiClient.updateReview(existingReview.id, {
            defect_status: status,
            overrides_detection: true,
            reviewer_name: '标注员',
          })
        } else {
          await apiClient.createReview({
            image_id: imageId,
            detection_id: bbox.sourceId,
            defect_type: bbox.defectType,
            defect_status: status,
            bbox_x: bbox.x,
            bbox_y: bbox.y,
            bbox_width: bbox.width,
            bbox_height: bbox.height,
            overrides_detection: true,
            reviewer_name: '标注员',
          })
        }
      } else if (bbox.sourceId) {
        await apiClient.updateReview(bbox.sourceId, {
          defect_status: status,
          reviewer_name: '标注员',
        })
      }
      message.success(`已标记为「${DEFECT_STATUS_LABELS[status]}」`)
      loadImageData(imageId)
    } catch (e: any) {
      message.error(e?.response?.data?.detail || '操作失败')
    }
  }

  const handleDeleteBbox = async (bbox: BBoxWithId) => {
    if (!bbox.sourceId) return
    try {
      if (bbox.source === 'model') {
        const existingReview = imageData?.reviews?.find(
          r => r.detection_id === bbox.sourceId
        )
        if (existingReview) {
          await apiClient.deleteReview(existingReview.id)
        }
      } else {
        await apiClient.deleteReview(bbox.sourceId)
      }
      message.success('已删除')
      loadImageData(imageId)
    } catch (e: any) {
      message.error(e?.response?.data?.detail || '删除失败')
    }
  }

  const handleRunInference = async () => {
    setRunning(true)
    try {
      const result = await apiClient.runSyncInference(imageId, forceFailure, seedValue || undefined)
      if (result.status === 'failed') {
        message.error(`推理失败: ${result.error}`)
      } else {
        message.success(`推理完成，检测到 ${result.detections?.length || 0} 个缺陷`)
      }
      setRunModalOpen(false)
      loadImageData(imageId)
    } catch (e: any) {
      message.error(e?.response?.data?.detail || '推理失败')
    } finally {
      setRunning(false)
    }
  }

  const getBboxStyle = (bbox: BBoxWithId) => {
    const isSelected = selectedBbox === bbox.id
    const color = DEFECT_TYPE_COLORS[bbox.defectType]
    const style = coords.bboxToStyle({
      x: bbox.x,
      y: bbox.y,
      width: bbox.width,
      height: bbox.height,
    })
    return {
      ...style,
      position: 'absolute' as const,
      border: `3px solid ${color}`,
      background: isSelected ? `${color}33` : 'transparent',
      boxShadow: isSelected ? `0 0 12px ${color}` : 'none',
      zIndex: isSelected ? 20 : 10,
      cursor: 'pointer',
      borderRadius: 2,
      transition: 'all 0.15s',
    }
  }

  const getTempBboxStyle = () => {
    if (!tempBbox) return {}
    const color = DEFECT_TYPE_COLORS[currentDefectType]
    const style = coords.bboxToStyle(tempBbox)
    return {
      ...style,
      position: 'absolute' as const,
      border: `3px dashed ${color}`,
      background: `${color}22`,
      zIndex: 30,
    }
  }

  const filteredBboxes = bboxes.filter(b =>
    (b.source === 'model' && showModelBoxes) ||
    (b.source === 'manual' && showManualBoxes)
  )

  const cycleRotation = () => {
    setRotation(r => (((r + 90) % 360) as RotationAngle))
  }

  if (loading) {
    return <div style={{ textAlign: 'center', padding: 100 }}><Spin size="large" /></div>
  }

  if (!imageData) {
    return <Empty description="图片不存在" />
  }

  const modelCount = bboxes.filter(b => b.source === 'model').length
  const manualCount = bboxes.filter(b => b.source === 'manual').length
  const reviewedCount = bboxes.filter(b => b.reviewStatus && b.reviewStatus !== 'pending_review').length

  return (
    <div>
      <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div>
          <Button icon={<ArrowLeftOutlined />} onClick={() => navigate(-1)} style={{ marginRight: 12 }}>
            返回
          </Button>
          <span style={{ fontSize: 18, fontWeight: 600 }}>图片复核: {imageData.original_filename}</span>
          <Tag style={{ marginLeft: 12 }} color={
            imageData.inference_status === 'completed' ? 'green' :
            imageData.inference_status === 'failed' ? 'red' :
            imageData.inference_status === 'processing' ? 'blue' : 'orange'
          }>
            推理: {imageData.inference_status === 'completed' ? '已完成' :
              imageData.inference_status === 'failed' ? '失败' :
              imageData.inference_status === 'processing' ? '进行中' : '待处理'}
          </Tag>
          {rotation !== 0 && (
            <Tag color="blue" style={{ marginLeft: 8 }}>旋转: {rotation}°</Tag>
          )}
        </div>
        <Space>
          <Button icon={<ReloadOutlined />} onClick={cycleRotation}>
            旋转 ({rotation}°)
          </Button>
          <Button icon={<ReloadOutlined />} onClick={() => loadImageData(imageId)}>刷新</Button>
          <Button icon={<PlayCircleOutlined />} onClick={() => setRunModalOpen(true)}>
            运行推理
          </Button>
        </Space>
      </div>

      <Row gutter={[16, 16]}>
        <Col xs={24} xl={17}>
          <Card
            title="红外图像标注"
            extra={
              <Space>
                <Radio.Group size="small" value={currentDefectType} onChange={(e: RadioChangeEvent) => setCurrentDefectType(e.target.value)}>
                  {(Object.keys(DEFECT_TYPE_LABELS) as DefectType[]).map(t => (
                    <Radio.Button key={t} value={t} style={{ borderColor: DEFECT_TYPE_COLORS[t], color: DEFECT_TYPE_COLORS[t] }}>
                      {DEFECT_TYPE_LABELS[t]}
                    </Radio.Button>
                  ))}
                </Radio.Group>
                <Button
                  type={isDrawing ? 'primary' : 'default'}
                  danger={isDrawing}
                  icon={<PlusOutlined />}
                  onClick={() => setIsDrawing(!isDrawing)}
                >
                  {isDrawing ? '取消绘制' : '开始标注'}
                </Button>
              </Space>
            }
          >
            {imageData.inference_error && (
              <div style={{ padding: 8, background: '#fff1f0', color: '#f5222d', marginBottom: 12, borderRadius: 4 }}>
                <CloseCircleOutlined style={{ marginRight: 8 }} />
                推理错误: {imageData.inference_error}
              </div>
            )}
            {isDrawing && (
              <div style={{ padding: 8, background: '#e6f7ff', marginBottom: 12, borderRadius: 4, color: '#1890ff' }}>
                <PlusOutlined style={{ marginRight: 8 }} />
                正在绘制「{DEFECT_TYPE_LABELS[currentDefectType]}」标注框 - 在图片上按住鼠标拖拽绘制
              </div>
            )}

            <div
              ref={containerRef}
              style={{
                position: 'relative',
                width: '100%',
                background: '#000',
                borderRadius: 4,
                overflow: 'hidden',
                userSelect: 'none',
                display: 'flex',
                justifyContent: 'center',
                alignItems: 'center',
                minHeight: 300,
              }}
              onMouseDown={handleMouseDown}
              onMouseMove={handleMouseMove}
              onMouseUp={handleMouseUp}
              onMouseLeave={handleMouseUp}
            >
              <img
                ref={imgRef}
                src={apiClient.getImageRawUrl(imageId)}
                alt={imageData.original_filename}
                onLoad={handleImgLoad}
                style={{
                  display: 'block',
                  maxWidth: '100%',
                  maxHeight: '70vh',
                  objectFit: 'contain',
                  cursor: isDrawing ? 'crosshair' : 'default',
                  transform: `rotate(${rotation}deg)`,
                  transition: 'transform 0.2s',
                }}
                draggable={false}
              />

              {filteredBboxes.map(bbox => (
                <div
                  key={bbox.id}
                  onClick={(e) => { e.stopPropagation(); setSelectedBbox(bbox.id) }}
                  style={getBboxStyle(bbox)}
                >
                  <div style={{
                    position: 'absolute',
                    top: -26,
                    left: -3,
                    background: DEFECT_TYPE_COLORS[bbox.defectType],
                    color: '#fff',
                    padding: '2px 8px',
                    borderRadius: 3,
                    fontSize: 12,
                    whiteSpace: 'nowrap',
                    display: 'flex',
                    alignItems: 'center',
                    gap: 6,
                  }}>
                    <span>{DEFECT_TYPE_LABELS[bbox.defectType]}</span>
                    {bbox.confidence !== undefined && (
                      <span style={{ opacity: 0.9, fontSize: 11 }}>
                        {(bbox.confidence * 100).toFixed(0)}%
                      </span>
                    )}
                    {bbox.source === 'manual' && (
                      <EditOutlined style={{ fontSize: 11 }} />
                    )}
                    {bbox.reviewStatus && bbox.reviewStatus !== 'pending_review' && (
                      <Tag
                        color={DEFECT_STATUS_COLORS[bbox.reviewStatus]}
                        style={{ margin: 0, padding: '0 4px', fontSize: 10, lineHeight: '14px' }}
                      >
                        {DEFECT_STATUS_LABELS[bbox.reviewStatus]}
                      </Tag>
                    )}
                  </div>
                </div>
              ))}

              {tempBbox && tempBbox.width > 0.001 && tempBbox.height > 0.001 && (
                <div style={getTempBboxStyle()} />
              )}
            </div>

            <div style={{ marginTop: 12, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <Space>
                <Tag style={{ marginLeft: 0 }}>模型检测: {modelCount}</Tag>
                <Tag color="purple">人工标注: {manualCount}</Tag>
                <Tag color="green">已复核: {reviewedCount}</Tag>
                <Tag color="orange">待复核: {bboxes.length - reviewedCount}</Tag>
              </Space>
              <Space size="small">
                <span style={{ fontSize: 12, color: '#666' }}>显示:</span>
                <Checkbox checked={showModelBoxes} onChange={e => setShowModelBoxes(e.target.checked)}>模型</Checkbox>
                <Checkbox checked={showManualBoxes} onChange={e => setShowManualBoxes(e.target.checked)}>人工</Checkbox>
              </Space>
            </div>
            {coords.geometry && (
              <div style={{ marginTop: 8, fontSize: 11, color: '#999' }}>
                原图: {naturalSize.w}×{naturalSize.h}px · 渲染: {Math.round(coords.geometry.renderedWidth)}×{Math.round(coords.geometry.renderedHeight)}px · 偏移: ({Math.round(coords.geometry.offsetX)},{Math.round(coords.geometry.offsetY)})px
              </div>
            )}
          </Card>
        </Col>

        <Col xs={24} xl={7}>
          <Card
            title="缺陷列表"
            size="small"
            style={{ marginBottom: 16 }}
          >
            {bboxes.length === 0 ? (
              <Empty description="暂无检测结果" style={{ padding: 24 }} />
            ) : (
              <List
                size="small"
                dataSource={bboxes}
                style={{ maxHeight: 520, overflowY: 'auto' }}
                renderItem={(bbox) => {
                  const isSelected = selectedBbox === bbox.id
                  return (
                    <List.Item
                      key={bbox.id}
                      onClick={() => setSelectedBbox(bbox.id)}
                      style={{
                        padding: '10px 12px',
                        cursor: 'pointer',
                        background: isSelected ? '#e6f7ff' : undefined,
                        borderLeft: `3px solid ${DEFECT_TYPE_COLORS[bbox.defectType]}`,
                        marginBottom: 4,
                        borderRadius: 4,
                      }}
                    >
                      <div style={{ width: '100%' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
                          <Space>
                            <Tag color={DEFECT_TYPE_COLORS[bbox.defectType]} style={{ margin: 0 }}>
                              {DEFECT_TYPE_LABELS[bbox.defectType]}
                            </Tag>
                            <Tag style={{ margin: 0 }} color={bbox.source === 'model' ? 'blue' : 'purple'}>
                              {bbox.source === 'model' ? '模型' : '人工'}
                            </Tag>
                          </Space>
                          {bbox.reviewStatus ? (
                            <Tag color={DEFECT_STATUS_COLORS[bbox.reviewStatus]} style={{ margin: 0 }}>
                              {DEFECT_STATUS_LABELS[bbox.reviewStatus]}
                            </Tag>
                          ) : (
                            <Tag color="orange" style={{ margin: 0 }}>待复核</Tag>
                          )}
                        </div>
                        <div style={{ fontSize: 12, color: '#666', marginBottom: 6 }}>
                          {bbox.confidence !== undefined && (
                            <span>置信度: {(bbox.confidence * 100).toFixed(1)}%</span>
                          )}
                          {bbox.thermalScore !== undefined && (
                            <span style={{ marginLeft: 12 }}>热异常: {bbox.thermalScore?.toFixed(1)}</span>
                          )}
                          <span style={{ marginLeft: 12 }}>
                            位置: ({(bbox.x * 100).toFixed(0)}%,{(bbox.y * 100).toFixed(0)}%) 尺寸: {(bbox.width * 100).toFixed(0)}%×{(bbox.height * 100).toFixed(0)}%
                          </span>
                        </div>
                        {isSelected && (
                          <Space size="small" wrap>
                            <Button
                              size="small"
                              type="primary"
                              icon={<CheckCircleOutlined />}
                              onClick={() => handleQuickReview(bbox, 'confirmed_defect')}
                            >确认缺陷</Button>
                            <Button
                              size="small"
                              icon={<CloseCircleOutlined />}
                              onClick={() => handleQuickReview(bbox, 'false_positive')}
                            >误报</Button>
                            <Button
                              size="small"
                              icon={<RetweetOutlined />}
                              onClick={() => handleQuickReview(bbox, 'needs_reshoot')}
                            >需复拍</Button>
                            <Button
                              size="small"
                              icon={<EditOutlined />}
                              onClick={() => openReviewModal(bbox)}
                            >编辑</Button>
                            <Popconfirm
                              title="确定删除此标注？"
                              onConfirm={() => handleDeleteBbox(bbox)}
                            >
                              <Button size="small" danger icon={<DeleteOutlined />} />
                            </Popconfirm>
                          </Space>
                        )}
                      </div>
                    </List.Item>
                  )
                }}
              />
            )}
          </Card>

          <Card title="图片信息" size="small">
            <Descriptions column={1} size="small">
              <Descriptions.Item label="风机">{imageData.blade ? `#${imageData.blade.turbine_id}` : '-'}</Descriptions.Item>
              <Descriptions.Item label="叶片">{imageData.blade?.blade_number || '-'}</Descriptions.Item>
              <Descriptions.Item label="叶面">{imageData.surface_type || '-'}</Descriptions.Item>
              <Descriptions.Item label="尺寸">
                {imageData.image_width && imageData.image_height
                  ? `${imageData.image_width} x ${imageData.image_height}`
                  : naturalSize.w ? `${naturalSize.w} x ${naturalSize.h}` : '-'}
              </Descriptions.Item>
              <Descriptions.Item label="文件大小">
                {imageData.file_size ? `${(imageData.file_size / 1024).toFixed(1)} KB` : '-'}
              </Descriptions.Item>
              <Descriptions.Item label="序号">#{imageData.seq_number + 1}</Descriptions.Item>
              <Descriptions.Item label="旋转">{rotation}°</Descriptions.Item>
            </Descriptions>
          </Card>
        </Col>
      </Row>

      <Modal
        title={editingBbox ? `复核 - ${DEFECT_TYPE_LABELS[editingBbox.defectType]}` : '复核'}
        open={reviewModalOpen}
        onCancel={() => setReviewModalOpen(false)}
        footer={null}
        width={520}
        destroyOnClose
      >
        <Form form={reviewForm} layout="vertical" onFinish={handleReviewSubmit}>
          <Row gutter={16}>
            <Col span={12}>
              <Form.Item name="defect_type" label="缺陷类型" rules={[{ required: true }]}>
                <Select>
                  {(Object.keys(DEFECT_TYPE_LABELS) as DefectType[]).map(t => (
                    <Option key={t} value={t}>{DEFECT_TYPE_LABELS[t]}</Option>
                  ))}
                </Select>
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="defect_status" label="复核状态" rules={[{ required: true }]}>
                <Select>
                  {(Object.keys(DEFECT_STATUS_LABELS) as DefectStatus[]).map(s => (
                    <Option key={s} value={s}>{DEFECT_STATUS_LABELS[s]}</Option>
                  ))}
                </Select>
              </Form.Item>
            </Col>
          </Row>
          <Form.Item name="thermal_anomaly_score" label="热异常评分 (0-10)">
            <Slider min={0} max={10} step={0.1} />
          </Form.Item>
          <Row gutter={16}>
            <Col span={12}>
              <Form.Item name="reviewer_name" label="复核人">
                <Input placeholder="请输入复核人姓名" />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item name="reviewer_notes" label="复核备注">
            <TextArea rows={3} placeholder="请输入复核备注信息" />
          </Form.Item>
          <div style={{ textAlign: 'right' }}>
            <Space>
              <Button onClick={() => setReviewModalOpen(false)}>取消</Button>
              <Button type="primary" htmlType="submit">保存</Button>
            </Space>
          </div>
        </Form>
      </Modal>

      <Modal
        title="运行模型推理"
        open={runModalOpen}
        onCancel={() => setRunModalOpen(false)}
        footer={null}
        width={480}
      >
        <div style={{ marginBottom: 16 }}>
          <div style={{ marginBottom: 8, fontWeight: 500 }}>推理选项</div>
          <div style={{ padding: 12, background: '#fafafa', borderRadius: 6 }}>
            <div style={{ marginBottom: 12 }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <input
                  type="checkbox"
                  checked={forceFailure}
                  onChange={e => setForceFailure(e.target.checked)}
                />
                <span>模拟推理失败 (用于测试失败处理流程)</span>
              </label>
            </div>
            <div>
              <div style={{ marginBottom: 4, fontSize: 12, color: '#666' }}>
                随机种子 (用于复现检测结果，留空使用随机)
              </div>
              <InputNumber
                style={{ width: '100%' }}
                value={seedValue}
                onChange={v => setSeedValue(v as number | null)}
                placeholder="整数，如 42"
                min={0}
              />
            </div>
          </div>
        </div>
        <div style={{ textAlign: 'right' }}>
          <Space>
            <Button onClick={() => setRunModalOpen(false)}>取消</Button>
            <Button type="primary" loading={running} onClick={handleRunInference}>
              开始推理
            </Button>
          </Space>
        </div>
      </Modal>
    </div>
  )
}
