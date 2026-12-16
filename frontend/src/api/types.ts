export type Role = 'READER' | 'ADMIN' | 'SUPERUSER'

export type Page<T> = {
  items: T[]
  total: number
  limit: number
  offset: number
}

export type Principal = {
  user_code: string
  role: Role
}

export type LoginResponse = Principal & {
  access_token: string
  token_type: 'bearer'
}

export type StructureStatus =
  | 'UNPROCESSED'
  | 'VALID'
  | 'INVALID'
  | 'UNSUPPORTED'
  | 'MISSING'

export type StructureSearchMode =
  | 'EXACT'
  | 'SUBSTRUCTURE'
  | 'SIMILARITY'

export type CompoundBottleLocation = {
  bottle_id: string
  sub_location_name: string
}

export type Compound = {
  cims_id: number
  name_prefix: string | null
  name: string
  cas_number: string | null
  ec_number: string | null
  reach_number: string | null
  index_number: string | null
  internal_references: string | null
  molecular_formula: string | null
  molecular_weight: string | null
  monoisotopic_mass: string | null
  bottle_count: number
  bottle_locations: CompoundBottleLocation[]
  structure_status: StructureStatus
  source_smiles: string | null
  canonical_smiles: string | null
  inchikey: string | null
  structure_parse_error: string | null
  structure_image_url: string | null
  is_active: boolean
  created_at: string
  updated_at: string
}

export type MolecularWeightOrder = 'asc' | 'desc'

export type StructureSearchResult = Compound & {
  score: number | null
}

export type StructureSearchRequest = {
  source_smiles: string
  source_molfile?: string
  mode: StructureSearchMode
  threshold: number
  limit: number
  offset: number
}

export type StructureSearchResponse = Page<StructureSearchResult> & {
  mode: StructureSearchMode
  query_canonical_smiles: string
  query_smarts?: string | null
  threshold: number
}

export type LocationType = {
  code: string
  display_name: string
  source_label_sv: string | null
  is_active: boolean
}

export type Location = {
  id: number
  department_id: number
  source_room_id: number | null
  source_room_barcode: string | null
  name: string
  room_database: string | null
  directory_path: string | null
  property_name: string | null
  building: string | null
  floor: string | null
  kind: 'ROOM' | 'USER_HUB'
  is_active: boolean
}

export type User = {
  user_code: string
  display_name: string
  email: string | null
  is_active: boolean
  created_at: string
  updated_at: string
}

export type UserCreateRequest = {
  display_name: string
  email?: string
}

export type SubLocation = {
  id: number
  location_id: number
  name: string
  kind: 'ROOM' | 'STORAGE' | 'USER'
  source_storage_id: number | null
  source_room_id: number | null
  barcode: string | null
  user_code: string | null
  scanner_label: string | null
  accepted_location_types: string[]
  is_active: boolean
}

export type LabelPrintResponse = {
  label_type: 'BOTTLE' | 'SUBLOCATION'
  barcode: string
  short_text: string
  printer: string
}

export type BottleStatus = 'AVAILABLE' | 'CHECKED_OUT' | 'DISCARDED' | 'MISSING'

export type Bottle = {
  bottle_id: string
  created_by_user_code: string | null
  cims_id: number
  compound_name: string
  structure_status: StructureStatus
  inventory_registration_id: number
  sub_location_id: number
  sub_location_name: string
  sub_location_kind: 'ROOM' | 'STORAGE' | 'USER'
  sub_location_barcode: string | null
  sub_location_scanner_label: string | null
  location_type: string | null
  quantity_value: string | null
  quantity_unit: string | null
  normalized_quantity_value: string | null
  normalized_quantity_unit: string | null
  item_count: number | null
  supplier_id: number | null
  supplier_name: string | null
  purchaser_reference: string | null
  article_number: string | null
  concentration: string | null
  package_size: string | null
  package_unit: string | null
  quality: string | null
  batch_number: string | null
  expiry_raw: string | null
  expiry_date: string | null
  free_text: string | null
  import_country: string | null
  status: BottleStatus
  is_placeholder_id: boolean
  discarded_at: string | null
  discard_reason: string | null
  location_id: number | null
  location_name: string | null
  user_code: string | null
  source_year: number | null
  source_inventory_id: number | null
  department_id: number | null
  department_name: string | null
  registration_local_name: string | null
  registration_comment: string | null
  created_at: string
  updated_at: string
}

export type InventoryRegistration = {
  id: number
  cims_id: number
  source_year: number | null
  source_inventory_id: number | null
  department_id: number
  department_name: string
  home_sub_location_id: number
  home_sub_location_name: string
  local_name: string | null
  comment_text: string | null
  max_stored_quantity_value: string | null
  max_stored_quantity_unit: string | null
  discarded_at: string | null
  bottle_count: number
  created_at: string
  updated_at: string
}

export type BottleCreate = {
  bottle_id: string
  sub_location_id: number
  location_type: string
  quantity_value?: string | null
  quantity_unit?: string | null
  item_count?: number | null
  supplier_id?: number | null
  purchaser_reference?: string | null
  article_number?: string | null
  concentration?: string | null
  package_size?: string | null
  package_unit?: string | null
  quality?: string | null
  batch_number?: string | null
  expiry_date?: string | null
  free_text?: string | null
  import_country?: string | null
}

export type CloneBottleOverrides = Omit<
  BottleCreate,
  'bottle_id' | 'sub_location_id' | 'location_type'
> & {
  location_type: string | null
}

export type InventoryRegistrationCreate = {
  department_id: number
  home_sub_location_id: number
  local_name?: string | null
  comment_text?: string | null
  max_stored_quantity_value?: string | null
  max_stored_quantity_unit?: string | null
}

export type RegisterCompoundRequest = {
  name: string
  name_prefix?: string | null
  cas_number?: string | null
  ec_number?: string | null
  reach_number?: string | null
  index_number?: string | null
  internal_references?: string | null
  molecular_weight?: string | null
  registration: InventoryRegistrationCreate
  bottles: BottleCreate[]
}

export type RegisterCompoundStructureRequest = {
  name: string
  name_prefix?: string | null
  cas_number?: string | null
  ec_number?: string | null
  reach_number?: string | null
  index_number?: string | null
  internal_references?: string | null
  source_smiles: string
}

export type AddBottlesRequest = {
  inventory_registration_id: number
  bottles: BottleCreate[]
}

export type RegisterInventoryResponse = {
  cims_id: number
  inventory_registration_id: number
  bottle_ids: string[]
}

export type BottleEventType =
  | 'IMPORTED'
  | 'REGISTERED'
  | 'CHECKED_OUT'
  | 'CHECKED_IN'
  | 'DISCARDED'
  | 'RESTORED'
  | 'MOVED'
  | 'QUANTITY_ADJUSTED'
  | 'COMMENTED'
  | 'BARCODE_REPLACED'
  | 'LOCATION_TYPE_CHANGED'

export type BottleEvent = {
  id: number
  bottle_id: string
  event_type: BottleEventType
  actor_user_code: string | null
  actor_user_display_name: string | null
  from_sub_location_id: number | null
  to_sub_location_id: number | null
  previous_status: BottleStatus | null
  new_status: BottleStatus | null
  previous_location_type: string | null
  new_location_type: string | null
  quantity_delta: string | null
  note: string | null
  occurred_at: string
}

export type BottleMutation = {
  bottle: Bottle
  event: BottleEvent
}

export type BottleMoveResult = {
  bottle_id: string
  from_sub_location_id: number
  to_sub_location_id: number
  previous_location_type: string | null
  new_location_type: string | null
  location_type_was_assigned: boolean
}

export type StagedBottle = {
  id: number
  import_batch_id: number
  source_row_number: number
  source_year: number | null
  source_inventory_id: number | null
  source_transaction_id: number | null
  source_record_type: string | null
  candidate_bottle_id: string | null
  cims_id: number | null
  compound_name: string | null
  inventory_registration_id: number | null
  validation_status:
    | 'PENDING'
    | 'VALID'
    | 'WARNING'
    | 'ERROR'
    | 'IMPORTED'
    | 'SKIPPED'
  validation_messages: Array<Record<string, unknown>> | null
  raw_row: Record<string, unknown>
  created_at: string
}

export type Department = {
  id: number
  source_org_id: number | null
  name: string
  business_area: string | null
}

export type Supplier = {
  id: number
  source_supplier_id: number | null
  name: string | null
}

export type BottleFilterOptions = {
  departments: Department[]
  suppliers: Supplier[]
  units: string[]
}

export type DataQualityAlias = {
  code: string
  configured_name: string
  source_names: string[]
}

export type DataQuality = {
  summary: {
    missing_barcode: number
    missing_structure: number
    no_storage_barcode: number
    unclassified_location_type: number
    unresolved_user_aliases: number
    staged_bottles: number
  }
  aliases: DataQualityAlias[]
}

export type BottleFilters = {
  bottle_id?: string
  cims_id?: number
  location_id?: number
  sub_location_id?: number
  user_code?: string
  status?: BottleStatus
  location_type?: string
  department_id?: number
  supplier_id?: number
  unit?: string
  expiry_from?: string
  expiry_to?: string
  unclassified?: boolean
}
