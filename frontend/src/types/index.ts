export interface Turbine {
  id: number
  turbine_code: string
  farm_name: string
  location?: string
  capacity_kw?: number
  created_at: string
  updated_at: string
}

export interface Blade {
  id: number
  turbine_id: number
  blade_number: string
  blade_serial?: string
  length_meters?: number
  manufacturer?: string
  created_at: string
}

export interface InspectionBatch {
  id: number
  batch_code: string
  turbine_id: number
  inspection_date: string
  inspector_name?: string
  weather_condition?: string
  notes?: string
  total_images: number
  processed_images: number
  status: string
  created_at: string
  updated_at: string
  turbine?: Turbine
}

export type InferenceStatus = 'pending' | 'processing' | 'completed' | 'failed'

export interface ImageAsset {
  id: number
  batch_id: number
  blade_id: number
  original_filename: string
  storage_path: string
  thumbnail_path?: string
  image_width?: number
  image_height?: number
  file_size?: number
  surface_type?: string
  capture_angle?: number
  seq_number: number
  inference_status: InferenceStatus
  inference_error?: string
  created_at: string
  blade?: Blade
  detections?: ModelDetection[]
  reviews?: ReviewLabel[]
}

export type DefectType = 'debonding' | 'water_intrusion' | 'lightning_hotspot' | 'edge_crack'

export const DEFECT_TYPE_LABELS: Record<DefectType, string> = {
  debonding: '叶片脱粘',
  water_intrusion: '叶片进水',
  lightning_hotspot: '雷击热斑',
  edge_crack: '边缘裂纹',
}

export const DEFECT_TYPE_COLORS: Record<DefectType, string> = {
  debonding: '#f5222d',
  water_intrusion: '#1890ff',
  lightning_hotspot: '#fa8c16',
  edge_crack: '#52c41a',
}

export type DefectStatus = 'pending_review' | 'confirmed_defect' | 'false_positive' | 'needs_reshoot'

export const DEFECT_STATUS_LABELS: Record<DefectStatus, string> = {
  pending_review: '待复核',
  confirmed_defect: '确认缺陷',
  false_positive: '误报',
  needs_reshoot: '需复拍',
}

export const DEFECT_STATUS_COLORS: Record<DefectStatus, string> = {
  pending_review: 'orange',
  confirmed_defect: 'red',
  false_positive: 'green',
  needs_reshoot: 'blue',
}

export interface ModelDetection {
  id: number
  image_id: number
  defect_type: DefectType
  confidence: number
  bbox_x: number
  bbox_y: number
  bbox_width: number
  bbox_height: number
  thermal_anomaly_score: number
  max_temperature?: number
  min_temperature?: number
  avg_temperature?: number
  model_version?: string
  inference_time_ms?: number
  created_at: string
  review_label?: ReviewLabel | null
}

export interface ReviewLabel {
  id: number
  image_id: number
  detection_id?: number
  defect_type: DefectType
  defect_status: DefectStatus
  reviewer_notes?: string
  reviewer_name?: string
  bbox_x?: number
  bbox_y?: number
  bbox_width?: number
  bbox_height?: number
  thermal_anomaly_score?: number
  is_manual_annotation: boolean
  overrides_detection: boolean
  reviewed_at: string
  created_at: string
  detection?: ModelDetection
  image?: ImageAsset
  blade?: Blade
  turbine?: Turbine
}

export interface PaginatedResponse<T> {
  total: number
  page: number
  page_size: number
  total_pages?: number
  items: T[]
}

export interface BBox {
  x: number
  y: number
  width: number
  height: number
}

export interface OverviewStats {
  turbines: number
  batches: number
  images: {
    total: number
    completed: number
    failed: number
    pending: number
  }
  detections: {
    total: number
    by_type: Record<DefectType, number>
    avg_confidence: number
  }
  reviews: {
    total: number
    by_status: Record<DefectStatus, number>
  }
}

export type ReshootTaskStatus = 'open' | 'in_progress' | 'completed' | 'cancelled'
export type ReshootSeverity = 'low' | 'medium' | 'high' | 'critical'

export const RESHOOT_STATUS_LABELS: Record<ReshootTaskStatus, string> = {
  open: '待执行',
  in_progress: '进行中',
  completed: '已完成',
  cancelled: '已取消',
}

export const RESHOOT_STATUS_COLORS: Record<ReshootTaskStatus, string> = {
  open: 'orange',
  in_progress: 'blue',
  completed: 'green',
  cancelled: 'default',
}

export const RESHOOT_SEVERITY_LABELS: Record<ReshootSeverity, string> = {
  low: '低',
  medium: '中',
  high: '高',
  critical: '致命',
}

export const RESHOOT_SEVERITY_COLORS: Record<ReshootSeverity, string> = {
  low: '#52c41a',
  medium: '#faad14',
  high: '#fa8c16',
  critical: '#f5222d',
}

export interface ReshootTask {
  id: number
  task_code: string
  review_label_id: number
  image_asset_id: number
  blade_id: number
  turbine_id: number
  defect_type: DefectType
  severity: ReshootSeverity
  task_status: ReshootTaskStatus
  bbox_x?: number
  bbox_y?: number
  bbox_width?: number
  bbox_height?: number
  thermal_anomaly_score?: number
  suggested_camera_angle?: number
  suggested_focal_length?: string
  flight_altitude_meters?: number
  thermal_position_hint?: string
  deadline: string
  assigned_to?: string
  priority: number
  notes?: string
  closed_at?: string
  closed_by?: string
  closure_notes?: string
  created_at: string
  updated_at: string
  turbine?: Turbine
  blade?: Blade
  image_asset?: ImageAsset
  review_label?: ReviewLabel
}

export interface ReshootDispatchResult {
  tasks_created: number
  tasks_skipped_existing: number
  tasks_skipped_invalid: number
  task_ids: number[]
}

export interface ReshootStats {
  total: number
  open: number
  in_progress: number
  completed: number
  cancelled: number
  overdue: number
  by_severity: Record<ReshootSeverity, number>
}
