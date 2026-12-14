import type { BottleCreate } from '../api/types'

export type BottleDraft = {
  bottle_id: string
  sub_location_id: string
  location_type: string
  quantity_value: string
  quantity_unit: string
  supplier_id: string
  batch_number: string
  article_number: string
  expiry_date: string
  free_text: string
}

export const emptyBottleDraft = (): BottleDraft => ({
  bottle_id: '',
  sub_location_id: '',
  location_type: '',
  quantity_value: '',
  quantity_unit: '',
  supplier_id: '',
  batch_number: '',
  article_number: '',
  expiry_date: '',
  free_text: '',
})

export function bottleDraftToPayload(draft: BottleDraft): BottleCreate {
  if (!draft.bottle_id.trim()) {
    throw new Error('Enter the scanned bottle barcode.')
  }
  if (draft.bottle_id.trim().length > 6) {
    throw new Error('Bottle barcodes cannot be longer than 6 characters.')
  }
  if (!draft.sub_location_id) {
    throw new Error('Select the bottle destination.')
  }
  if (!draft.location_type) {
    throw new Error('Select the bottle location type.')
  }
  const hasQuantity = Boolean(draft.quantity_value.trim())
  const hasUnit = Boolean(draft.quantity_unit.trim())
  if (hasQuantity !== hasUnit) {
    throw new Error('Quantity and unit must be supplied together.')
  }

  return {
    bottle_id: draft.bottle_id.trim(),
    sub_location_id: Number(draft.sub_location_id),
    location_type: draft.location_type,
    quantity_value: hasQuantity ? draft.quantity_value : undefined,
    quantity_unit: hasUnit ? draft.quantity_unit.trim() : undefined,
    supplier_id: draft.supplier_id
      ? Number(draft.supplier_id)
      : undefined,
    batch_number: draft.batch_number.trim() || undefined,
    article_number: draft.article_number.trim() || undefined,
    expiry_date: draft.expiry_date || undefined,
    free_text: draft.free_text.trim() || undefined,
  }
}
