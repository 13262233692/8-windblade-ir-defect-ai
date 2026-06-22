export type ObjectFitMode = 'contain' | 'cover' | 'fill' | 'none'

export type RotationAngle = 0 | 90 | 180 | 270

export interface NormalizedBBox {
  x: number
  y: number
  width: number
  height: number
}

export interface PixelBBox {
  x: number
  y: number
  width: number
  height: number
}

export interface CoordinateTransformOptions {
  /** 图片原始（自然）宽度 */
  naturalWidth: number
  /** 图片原始（自然）高度 */
  naturalHeight: number
  /** 容器实际显示宽度（像素） */
  containerWidth: number
  /** 容器实际显示高度（像素） */
  containerHeight: number
  /** CSS object-fit 模式 */
  objectFit?: ObjectFitMode
  /** 图片旋转角度，顺时针 */
  rotation?: RotationAngle
}

export interface RenderedImageGeometry {
  /** 图片渲染后在容器内的实际显示宽度 */
  renderedWidth: number
  /** 图片渲染后在容器内的实际显示高度 */
  renderedHeight: number
  /** 图片渲染后左上角在容器内的 X 偏移（padding） */
  offsetX: number
  /** 图片渲染后左上角在容器内的 Y 偏移（padding） */
  offsetY: number
  /** 图片渲染后宽高是否被旋转交换 */
  dimensionsSwapped: boolean
  /** 原始宽高比 */
  aspectRatio: number
}

/**
 * 计算图片在容器中经过 object-fit 和 rotation 后的实际几何参数（padding、scale等）。
 * 这是所有坐标转换的基础。
 */
export function computeRenderedGeometry(opts: CoordinateTransformOptions): RenderedImageGeometry {
  const {
    naturalWidth,
    naturalHeight,
    containerWidth,
    containerHeight,
    objectFit = 'contain',
    rotation = 0,
  } = opts

  const dimensionsSwapped = rotation === 90 || rotation === 270

  const effectiveNaturalW = dimensionsSwapped ? naturalHeight : naturalWidth
  const effectiveNaturalH = dimensionsSwapped ? naturalWidth : naturalHeight
  const aspectRatio = effectiveNaturalW / effectiveNaturalH

  let renderedWidth = 0
  let renderedHeight = 0

  switch (objectFit) {
    case 'fill':
      renderedWidth = containerWidth
      renderedHeight = containerHeight
      break
    case 'cover': {
      const scaleW = containerWidth / effectiveNaturalW
      const scaleH = containerHeight / effectiveNaturalH
      const scale = Math.max(scaleW, scaleH)
      renderedWidth = effectiveNaturalW * scale
      renderedHeight = effectiveNaturalH * scale
      break
    }
    case 'none':
      renderedWidth = effectiveNaturalW
      renderedHeight = effectiveNaturalH
      break
    case 'contain':
    default: {
      const scaleW = containerWidth / effectiveNaturalW
      const scaleH = containerHeight / effectiveNaturalH
      const scale = Math.min(scaleW, scaleH)
      renderedWidth = effectiveNaturalW * scale
      renderedHeight = effectiveNaturalH * scale
      break
    }
  }

  const offsetX = (containerWidth - renderedWidth) / 2
  const offsetY = (containerHeight - renderedHeight) / 2

  return {
    renderedWidth,
    renderedHeight,
    offsetX,
    offsetY,
    dimensionsSwapped,
    aspectRatio,
  }
}

/**
 * 将「归一化原图坐标系」的坐标点转换为「容器像素坐标系」的坐标点。
 *
 * 归一化原图坐标系：
 *   - x ∈ [0,1] 表示原图的宽方向比例
 *   - y ∈ [0,1] 表示原图的高方向比例
 *   - 不受缩略图/缩放/容器影响，始终以原图为参考
 *
 * 容器像素坐标系：
 *   - 以容器左上角为 (0,0)，单位像素
 */
export function normalizedToContainerPixel(
  nx: number,
  ny: number,
  geo: RenderedImageGeometry,
  rotation: RotationAngle = 0
): { x: number; y: number } {
  let px = nx
  let py = ny

  switch (rotation) {
    case 90:
      px = 1 - ny
      py = nx
      break
    case 180:
      px = 1 - nx
      py = 1 - ny
      break
    case 270:
      px = ny
      py = 1 - nx
      break
    case 0:
    default:
      break
  }

  return {
    x: geo.offsetX + px * geo.renderedWidth,
    y: geo.offsetY + py * geo.renderedHeight,
  }
}

/**
 * 将「容器像素坐标系」的坐标点转换为「归一化原图坐标系」的坐标点。
 * 如果点击在图片外的 padding 区域，会被 clamp 到 [0,1]。
 */
export function containerPixelToNormalized(
  cx: number,
  cy: number,
  geo: RenderedImageGeometry,
  rotation: RotationAngle = 0
): { x: number; y: number } {
  const xInImage = (cx - geo.offsetX) / geo.renderedWidth
  const yInImage = (cy - geo.offsetY) / geo.renderedHeight

  let nx = clamp(xInImage, 0, 1)
  let ny = clamp(yInImage, 0, 1)

  switch (rotation) {
    case 90: {
      const orig = nx
      nx = ny
      ny = 1 - orig
      break
    }
    case 180:
      nx = 1 - nx
      ny = 1 - ny
      break
    case 270: {
      const orig = nx
      nx = 1 - ny
      ny = orig
      break
    }
    case 0:
    default:
      break
  }

  return { x: nx, y: ny }
}

/**
 * 将归一化 BBox（x,y,width,height ∈ [0,1] 原图坐标系）转换为容器 CSS style（像素）。
 * 返回值可直接用于绝对定位 div 的 left/top/width/height。
 */
export function normalizedBBoxToContainerStyle(
  bbox: NormalizedBBox,
  geo: RenderedImageGeometry,
  rotation: RotationAngle = 0
): { left: string; top: string; width: string; height: string } {
  const tl = normalizedToContainerPixel(bbox.x, bbox.y, geo, rotation)
  const br = normalizedToContainerPixel(bbox.x + bbox.width, bbox.y + bbox.height, geo, rotation)

  const left = Math.min(tl.x, br.x)
  const top = Math.min(tl.y, br.y)
  const width = Math.abs(br.x - tl.x)
  const height = Math.abs(br.y - tl.y)

  return {
    left: `${left}px`,
    top: `${top}px`,
    width: `${width}px`,
    height: `${height}px`,
  }
}

/**
 * 在容器内拖拽得到两个像素角点（start/end），计算出归一化原图 BBox。
 * 返回结果保证 x,y,width,height ∈ [0,1] 且 width,height > 0。
 */
export function containerPixelBBoxToNormalized(
  startX: number,
  startY: number,
  endX: number,
  endY: number,
  geo: RenderedImageGeometry,
  rotation: RotationAngle = 0
): NormalizedBBox {
  const p1 = containerPixelToNormalized(startX, startY, geo, rotation)
  const p2 = containerPixelToNormalized(endX, endY, geo, rotation)

  const x = Math.min(p1.x, p2.x)
  const y = Math.min(p1.y, p2.y)
  const w = Math.abs(p2.x - p1.x)
  const h = Math.abs(p2.y - p1.y)

  return clampNormalizedBBox({ x, y, width: w, height: h })
}

/**
 * 归一化 BBox 越界裁剪：保证 x,y ∈ [0,1]，width,height ∈ (0,1]，整体不超出 [0,1]^2。
 */
export function clampNormalizedBBox(bbox: NormalizedBBox, minSize = 0.005): NormalizedBBox {
  let x = clamp(bbox.x, 0, 1)
  let y = clamp(bbox.y, 0, 1)
  let w = clamp(bbox.width, minSize, 1)
  let h = clamp(bbox.height, minSize, 1)

  if (x + w > 1) w = Math.max(minSize, 1 - x)
  if (y + h > 1) h = Math.max(minSize, 1 - y)

  return { x: round4(x), y: round4(y), width: round4(w), height: round4(h) }
}

/**
 * 判断一个归一化 BBox 是否合法（在 [0,1] 内且有最小面积）。
 */
export function isValidNormalizedBBox(bbox: NormalizedBBox, minSize = 0.005): boolean {
  if (bbox.x < 0 || bbox.y < 0) return false
  if (bbox.x > 1 || bbox.y > 1) return false
  if (bbox.width <= 0 || bbox.height <= 0) return false
  if (bbox.width < minSize || bbox.height < minSize) return false
  if (bbox.x + bbox.width > 1.0001) return false
  if (bbox.y + bbox.height > 1.0001) return false
  return true
}

/**
 * 计算两个归一化 BBox 的 IoU（交并比），用于重复标注去重。
 */
export function bboxIoU(a: NormalizedBBox, b: NormalizedBBox): number {
  const ax1 = a.x
  const ay1 = a.y
  const ax2 = a.x + a.width
  const ay2 = a.y + a.height
  const bx1 = b.x
  const by1 = b.y
  const bx2 = b.x + b.width
  const by2 = b.y + b.height

  const interX1 = Math.max(ax1, bx1)
  const interY1 = Math.max(ay1, by1)
  const interX2 = Math.min(ax2, bx2)
  const interY2 = Math.min(ay2, by2)
  const interW = Math.max(0, interX2 - interX1)
  const interH = Math.max(0, interY2 - interY1)
  const interArea = interW * interH

  const areaA = a.width * a.height
  const areaB = b.width * b.height
  const union = areaA + areaB - interArea
  if (union <= 0) return 0
  return interArea / union
}

/**
 * React Hook：在组件里统一管理坐标转换上下文。
 * 传入当前容器尺寸、图片自然尺寸、object-fit、旋转角度，返回全部转换函数。
 */
export function useCoordinateSystem(
  naturalWidth: number,
  naturalHeight: number,
  containerWidth: number,
  containerHeight: number,
  objectFit: ObjectFitMode = 'contain',
  rotation: RotationAngle = 0
) {
  const hasValidSize =
    naturalWidth > 0 &&
    naturalHeight > 0 &&
    containerWidth > 0 &&
    containerHeight > 0

  const geometry = hasValidSize
    ? computeRenderedGeometry({
        naturalWidth,
        naturalHeight,
        containerWidth,
        containerHeight,
        objectFit,
        rotation,
      })
    : null

  const n2p = (nx: number, ny: number) =>
    geometry ? normalizedToContainerPixel(nx, ny, geometry, rotation) : { x: 0, y: 0 }

  const p2n = (cx: number, cy: number) =>
    geometry ? containerPixelToNormalized(cx, cy, geometry, rotation) : { x: 0, y: 0 }

  const bboxToStyle = (bbox: NormalizedBBox) =>
    geometry
      ? normalizedBBoxToContainerStyle(bbox, geometry, rotation)
      : { left: '0px', top: '0px', width: '0px', height: '0px' }

  const pixelBBoxToNormalized = (sx: number, sy: number, ex: number, ey: number) =>
    geometry
      ? containerPixelBBoxToNormalized(sx, sy, ex, ey, geometry, rotation)
      : { x: 0, y: 0, width: 0, height: 0 }

  return {
    geometry,
    hasValidSize,
    normalizedToPixel: n2p,
    pixelToNormalized: p2n,
    bboxToStyle,
    pixelBBoxToNormalized,
  }
}

function clamp(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v))
}

function round4(v: number): number {
  return Math.round(v * 10000) / 10000
}

/**
 * 计算一张缩略图在给定容器里（带 padding 的 object-fit:contain 场景）显示 BBox 的 style。
 * 这是给叶片展开图缩略图用的便捷函数。
 */
export function getThumbnailBBoxStyle(
  bbox: NormalizedBBox,
  thumbContainerWidth: number,
  thumbContainerHeight: number,
  naturalImageWidth: number,
  naturalImageHeight: number
) {
  if (!naturalImageWidth || !naturalImageHeight) {
    return { left: '0px', top: '0px', width: '0px', height: '0px', borderColor: '#f5222d' }
  }
  const geo = computeRenderedGeometry({
    naturalWidth: naturalImageWidth,
    naturalHeight: naturalImageHeight,
    containerWidth: thumbContainerWidth,
    containerHeight: thumbContainerHeight,
    objectFit: 'cover',
    rotation: 0,
  })
  return normalizedBBoxToContainerStyle(bbox, geo, 0)
}
