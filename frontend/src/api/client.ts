import axios from 'axios'
import type {
  Turbine, Blade, InspectionBatch, ImageAsset,
  ModelDetection, ReviewLabel, DefectType, DefectStatus,
  OverviewStats, PaginatedResponse, InferenceStatus
} from '../types'

const api = axios.create({
  baseURL: '/api',
  timeout: 60000,
})

export const apiClient = {
  health: () => api.get('/health'),

  listTurbines: (skip = 0, limit = 100) =>
    api.get('/turbines', { params: { skip, limit } }).then(r => r.data),

  getTurbine: (code: string) =>
    api.get<Turbine>(`/turbines/${code}`).then(r => r.data),

  createTurbine: (data: Partial<Turbine>) =>
    api.post<Turbine>('/turbines', data).then(r => r.data),

  listBlades: (turbineId: number) =>
    api.get<Blade[]>(`/turbines/${turbineId}/blades`).then(r => r.data),

  createBlade: (data: Partial<Blade>) =>
    api.post<Blade>('/turbines/blades', data).then(r => r.data),

  listBatches: (turbineId?: number, skip = 0, limit = 100) =>
    api.get('/batches', { params: { turbine_id: turbineId, skip, limit } }).then(r => r.data),

  getBatch: (id: number) =>
    api.get<InspectionBatch>(`/batches/${id}`).then(r => r.data),

  createBatch: (data: Partial<InspectionBatch>) =>
    api.post<InspectionBatch>('/batches', data).then(r => r.data),

  updateBatch: (id: number, data: Partial<InspectionBatch>) =>
    api.patch<InspectionBatch>(`/batches/${id}`, data).then(r => r.data),

  uploadBatchImages: (
    batchId: number,
    files: File[],
    bladeNumber: string,
    surfaceType?: string,
    autoInference = true
  ) => {
    const formData = new FormData()
    files.forEach(f => formData.append('files', f))
    formData.append('blade_number', bladeNumber)
    if (surfaceType) formData.append('surface_type', surfaceType)
    formData.append('auto_inference', String(autoInference))
    return api.post(`/batches/${batchId}/upload`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    }).then(r => r.data)
  },

  triggerBatchInference: (batchId: number) =>
    api.post(`/batches/${batchId}/trigger-inference`).then(r => r.data),

  listBatchImages: (
    batchId: number,
    bladeId?: number,
    inferenceStatus?: InferenceStatus,
    skip = 0,
    limit = 200
  ) =>
    api.get(`/batches/${batchId}/images`, {
      params: { blade_id: bladeId, inference_status: inferenceStatus, skip, limit },
    }).then(r => r.data),

  getImageDetail: (id: number) =>
    api.get<ImageAsset>(`/images/${id}`).then(r => r.data),

  getImageRawUrl: (id: number) => `/api/images/${id}/raw`,
  getImageThumbUrl: (id: number) => `/api/images/${id}/thumbnail`,

  submitInference: (imageIds: number[]) =>
    api.post('/inference/tasks', { image_ids: imageIds }).then(r => r.data),

  getTaskStatus: (taskId: string) =>
    api.get(`/inference/tasks/${taskId}`).then(r => r.data),

  getQueueStatus: () =>
    api.get('/inference/queue/status').then(r => r.data),

  runSyncInference: (imageId: number, forceFailure = false, seed?: number) =>
    api.post(`/inference/simulate/${imageId}`, null, {
      params: { force_failure: forceFailure, seed },
    }).then(r => r.data),

  createReview: (data: Partial<ReviewLabel>) =>
    api.post<ReviewLabel>('/reviews', data).then(r => r.data),

  getReview: (id: number) =>
    api.get<ReviewLabel>(`/reviews/${id}`).then(r => r.data),

  updateReview: (id: number, data: Partial<ReviewLabel>) =>
    api.patch<ReviewLabel>(`/reviews/${id}`, data).then(r => r.data),

  deleteReview: (id: number) =>
    api.delete(`/reviews/${id}`).then(r => r.data),

  confirmDefect: (id: number, reviewerName = 'user', notes = '') =>
    api.post<ReviewLabel>(`/reviews/${id}/confirm-defect`, null, {
      params: { reviewer_name: reviewerName, reviewer_notes: notes },
    }).then(r => r.data),

  markFalsePositive: (id: number, reviewerName = 'user', notes = '') =>
    api.post<ReviewLabel>(`/reviews/${id}/mark-false-positive`, null, {
      params: { reviewer_name: reviewerName, reviewer_notes: notes },
    }).then(r => r.data),

  markNeedsReshoot: (id: number, reviewerName = 'user', notes = '') =>
    api.post<ReviewLabel>(`/reviews/${id}/mark-needs-reshoot`, null, {
      params: { reviewer_name: reviewerName, reviewer_notes: notes },
    }).then(r => r.data),

  batchReview: (updates: Array<{ review_id: number; defect_status: DefectStatus; reviewer_name?: string; reviewer_notes?: string }>) =>
    api.post('/reviews/batch-review', updates.map(u => ({
      review_id: u.review_id,
      defect_status: u.defect_status,
      reviewer_name: u.reviewer_name,
      reviewer_notes: u.reviewer_notes,
    }))).then(r => r.data),

  overrideDetection: (detectionId: number, data: Partial<ReviewLabel>) =>
    api.post<ReviewLabel>('/reviews/override-detection', data, {
      params: { detection_id: detectionId },
    }).then(r => r.data),

  queryDefects: (params: {
    turbine_code?: string
    blade_number?: string
    defect_type?: DefectType
    defect_status?: DefectStatus
    confidence_min?: number
    confidence_max?: number
    batch_id?: number
    page?: number
    page_size?: number
  }) =>
    api.get('/query/defects', { params }).then(r => r.data as PaginatedResponse<ReviewLabel>),

  getOverviewStats: () =>
    api.get<OverviewStats>('/query/stats/overview').then(r => r.data),

  getStatsByTurbine: (limit = 20) =>
    api.get('/query/stats/by-turbine', { params: { limit } }).then(r => r.data),

  listReshootTasks: (params: {
    turbine_id?: number
    blade_id?: number
    task_status?: string
    severity?: string
    defect_type?: string
    assigned_to?: string
    only_overdue?: boolean
    page?: number
    page_size?: number
  } = {}) =>
    api.get('/reshoot/tasks', { params }).then(r => r.data as PaginatedResponse<any>),

  getReshootTask: (id: number) =>
    api.get(`/reshoot/tasks/${id}`).then(r => r.data),

  dispatchReshootTasks: (data: {
    turbine_id?: number
    blade_id?: number
    min_severity?: string
    min_thermal_score?: number
    defect_type?: string
    auto_assign_to?: string
    deadline_days?: number
  }) =>
    api.post('/reshoot/dispatch', data).then(r => r.data),

  createReshootFromReview: (reviewLabelId: number, data: any = {}) =>
    api.post('/reshoot/tasks/from-review', { ...data, review_label_id: reviewLabelId }).then(r => r.data),

  updateReshootTask: (id: number, data: any) =>
    api.patch(`/reshoot/tasks/${id}`, data).then(r => r.data),

  completeReshootTask: (id: number, closedBy: string, closureNotes?: string) =>
    api.post(`/reshoot/tasks/${id}/complete`, { closed_by: closedBy, closure_notes: closureNotes }).then(r => r.data),

  cancelReshootTask: (id: number, closedBy: string, closureNotes?: string) =>
    api.post(`/reshoot/tasks/${id}/cancel`, { closed_by: closedBy, closure_notes: closureNotes }).then(r => r.data),

  getReshootStats: (turbineId?: number, bladeId?: number) =>
    api.get('/reshoot/stats/summary', { params: { turbine_id: turbineId, blade_id: bladeId } }).then(r => r.data),
}
