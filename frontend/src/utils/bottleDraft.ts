import type { BottleCreate, CloneBottleOverrides } from '../api/types'

export type BottleDraft = {
  bottle_id: string
  sub_location_id: string
  location_type: string
  quantity_value: string
  quantity_unit: string
  item_count: string
  supplier_id: string
  purchaser_reference: string
  article_number: string
  concentration: string
  package_size: string
  package_unit: string
  quality: string
  batch_number: string
  expiry_date: string
  free_text: string
  import_country: string
}

export const emptyBottleDraft = (): BottleDraft => ({
  bottle_id: '',
  sub_location_id: '',
  location_type: '',
  quantity_value: '',
  quantity_unit: '',
  item_count: '',
  supplier_id: '',
  purchaser_reference: '',
  article_number: '',
  concentration: '',
  package_size: '',
  package_unit: '',
  quality: '',
  batch_number: '',
  expiry_date: '',
  free_text: '',
  import_country: '',
})

export function bottleDraftToPayload(draft: BottleDraft): BottleCreate {
  if (!draft.bottle_id.trim()) {
    throw new Error('Enter the scanned bottle barcode.')
  }
  if (draft.bottle_id.trim().length > 6) {
    throw new Error('Bottle barcodes cannot be longer than 6 characters.')
  }
  if (!draft.sub_location_id) {
    throw new Error('Select the bottle location.')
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
    item_count: draft.item_count
      ? Number(draft.item_count)
      : undefined,
    purchaser_reference:
      draft.purchaser_reference.trim() || undefined,
    article_number: draft.article_number.trim() || undefined,
    concentration: draft.concentration.trim() || undefined,
    package_size: draft.package_size.trim() || undefined,
    package_unit: draft.package_unit.trim() || undefined,
    quality: draft.quality.trim() || undefined,
    batch_number: draft.batch_number.trim() || undefined,
    expiry_date: draft.expiry_date || undefined,
    free_text: draft.free_text.trim() || undefined,
    import_country: draft.import_country.trim() || undefined,
  }
}

export function bottleDraftToCloneOverrides(
  draft: BottleDraft,
): CloneBottleOverrides {
  const hasQuantity = Boolean(draft.quantity_value.trim())
  const hasUnit = Boolean(draft.quantity_unit.trim())
  if (hasQuantity !== hasUnit) {
    throw new Error('Quantity and unit must be supplied together.')
  }
  return {
    location_type: draft.location_type || null,
    quantity_value: hasQuantity ? draft.quantity_value : null,
    quantity_unit: hasUnit ? draft.quantity_unit.trim() : null,
    item_count: draft.item_count
      ? Number(draft.item_count)
      : null,
    supplier_id: draft.supplier_id
      ? Number(draft.supplier_id)
      : null,
    purchaser_reference: draft.purchaser_reference.trim() || null,
    article_number: draft.article_number.trim() || null,
    concentration: draft.concentration.trim() || null,
    package_size: draft.package_size.trim() || null,
    package_unit: draft.package_unit.trim() || null,
    quality: draft.quality.trim() || null,
    batch_number: draft.batch_number.trim() || null,
    expiry_date: draft.expiry_date || null,
    free_text: draft.free_text.trim() || null,
    import_country: draft.import_country.trim() || null,
  }
}
