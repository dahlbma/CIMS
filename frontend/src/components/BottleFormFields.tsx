import type {
  LocationType,
  SubLocation,
  Supplier,
} from '../api/types'
import type { BottleDraft } from '../utils/bottleDraft'

type BottleFormFieldsProps = {
  draft: BottleDraft
  onChange: (draft: BottleDraft) => void
  subLocations: SubLocation[]
  locationTypes: LocationType[]
  suppliers: Supplier[]
  prefix?: string
  showBarcode?: boolean
  showLocation?: boolean
  requireLocationType?: boolean
  disabled?: boolean
}

export function BottleFormFields({
  draft,
  onChange,
  subLocations,
  locationTypes,
  suppliers,
  prefix = 'bottle',
  showBarcode = true,
  showLocation = true,
  requireLocationType = true,
  disabled = false,
}: BottleFormFieldsProps) {
  const destination = subLocations.find(
    (item) => item.id === Number(draft.sub_location_id),
  )
  const compatibleTypes =
    destination && destination.kind !== 'USER'
      ? locationTypes.filter((type) =>
          destination.accepted_location_types.includes(type.code),
        )
      : locationTypes

  function update<Key extends keyof BottleDraft>(
    key: Key,
    value: BottleDraft[Key],
  ) {
    const next = { ...draft, [key]: value }
    if (key === 'sub_location_id') {
      const nextDestination = subLocations.find(
        (item) => item.id === Number(value),
      )
      if (
        nextDestination?.kind !== 'USER' &&
        !nextDestination?.accepted_location_types.includes(
          next.location_type,
        )
      ) {
        next.location_type = ''
      }
    }
    onChange(next)
  }

  return (
    <div className="operation-form-grid">
      {showBarcode && (
        <label className="field">
          <span>Barcode</span>
          <input
            id={`${prefix}-barcode`}
            value={draft.bottle_id}
            onChange={(event) => update('bottle_id', event.target.value)}
            maxLength={6}
            placeholder="Scan or enter barcode"
            title="Bottle barcodes can contain at most 6 characters"
            required
            disabled={disabled}
          />
        </label>
      )}
      {showLocation && (
        <label className="field">
          <span>Location</span>
          <select
            id={`${prefix}-destination`}
            value={draft.sub_location_id}
            onChange={(event) =>
              update('sub_location_id', event.target.value)
            }
            required
            disabled={disabled}
          >
            <option value="">Select a location</option>
            {subLocations.map((subLocation) => (
              <option key={subLocation.id} value={subLocation.id}>
                {subLocation.name}
                {subLocation.scanner_label
                  ? ` — ${subLocation.scanner_label}`
                  : ''}
              </option>
            ))}
          </select>
        </label>
      )}
      <label className="field">
        <span>Location type</span>
        <select
          id={`${prefix}-location-type`}
          value={draft.location_type}
          onChange={(event) =>
            update('location_type', event.target.value)
          }
          disabled={!draft.sub_location_id || disabled}
          required={requireLocationType}
        >
          <option value="">
            {requireLocationType
              ? draft.sub_location_id
                ? 'Select a type'
                : 'Select a location first'
              : 'Keep current / no type'}
          </option>
          {compatibleTypes.map((type) => (
            <option key={type.code} value={type.code}>
              {type.display_name}
            </option>
          ))}
        </select>
      </label>
      <label className="field">
        <span>Quantity</span>
        <input
          id={`${prefix}-quantity`}
          type="number"
          min="0"
          step="any"
          value={draft.quantity_value}
          onChange={(event) =>
            update('quantity_value', event.target.value)
          }
          placeholder="Optional"
          disabled={disabled}
        />
      </label>
      <label className="field">
        <span>Unit</span>
        <input
          id={`${prefix}-unit`}
          value={draft.quantity_unit}
          onChange={(event) =>
            update('quantity_unit', event.target.value)
          }
          placeholder="g, ml, mol…"
          disabled={disabled}
        />
      </label>
      <label className="field">
        <span>Item count</span>
        <input
          id={`${prefix}-item-count`}
          type="number"
          min="0"
          step="1"
          value={draft.item_count}
          onChange={(event) =>
            update('item_count', event.target.value)
          }
          placeholder="Optional"
          disabled={disabled}
        />
      </label>
      <label className="field">
        <span>Supplier</span>
        <select
          id={`${prefix}-supplier`}
          value={draft.supplier_id}
          onChange={(event) => update('supplier_id', event.target.value)}
          disabled={disabled}
        >
          <option value="">Not supplied</option>
          {suppliers.map((supplier) => (
            <option key={supplier.id} value={supplier.id}>
              {supplier.name ||
                `Supplier ${supplier.source_supplier_id ?? supplier.id}`}
            </option>
          ))}
        </select>
      </label>
      <label className="field">
        <span>Purchaser reference</span>
        <input
          id={`${prefix}-purchaser-reference`}
          value={draft.purchaser_reference}
          onChange={(event) =>
            update('purchaser_reference', event.target.value)
          }
          disabled={disabled}
        />
      </label>
      <label className="field">
        <span>Batch number</span>
        <input
          id={`${prefix}-batch`}
          value={draft.batch_number}
          onChange={(event) =>
            update('batch_number', event.target.value)
          }
          disabled={disabled}
        />
      </label>
      <label className="field">
        <span>Article number</span>
        <input
          id={`${prefix}-article`}
          value={draft.article_number}
          onChange={(event) =>
            update('article_number', event.target.value)
          }
          disabled={disabled}
        />
      </label>
      <label className="field">
        <span>Concentration</span>
        <input
          id={`${prefix}-concentration`}
          value={draft.concentration}
          onChange={(event) =>
            update('concentration', event.target.value)
          }
          disabled={disabled}
        />
      </label>
      <label className="field">
        <span>Package size</span>
        <input
          id={`${prefix}-package-size`}
          value={draft.package_size}
          onChange={(event) =>
            update('package_size', event.target.value)
          }
          disabled={disabled}
        />
      </label>
      <label className="field">
        <span>Package unit</span>
        <input
          id={`${prefix}-package-unit`}
          value={draft.package_unit}
          onChange={(event) =>
            update('package_unit', event.target.value)
          }
          disabled={disabled}
        />
      </label>
      <label className="field">
        <span>Quality</span>
        <input
          id={`${prefix}-quality`}
          value={draft.quality}
          onChange={(event) => update('quality', event.target.value)}
          disabled={disabled}
        />
      </label>
      <label className="field">
        <span>Expiry date</span>
        <input
          id={`${prefix}-expiry`}
          type="date"
          value={draft.expiry_date}
          onChange={(event) => update('expiry_date', event.target.value)}
          disabled={disabled}
        />
      </label>
      <label className="field">
        <span>Import country</span>
        <input
          id={`${prefix}-import-country`}
          value={draft.import_country}
          onChange={(event) =>
            update('import_country', event.target.value)
          }
          disabled={disabled}
        />
      </label>
      <label className="field field--span-3">
        <span>Notes</span>
        <textarea
          id={`${prefix}-notes`}
          rows={2}
          value={draft.free_text}
          onChange={(event) => update('free_text', event.target.value)}
          disabled={disabled}
        />
      </label>
    </div>
  )
}
