-- ============================================================================
-- Store Operations POC — Migration 001: Canonical Schema & Constraints
-- Engine: PostgreSQL 18+ (migrated from SQLite per ADR-001)
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS evidence;

-- ----------------------------------------------------------------------------
-- 1. Core Reference & Master Data
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS stores (
    store_id            VARCHAR(10) PRIMARY KEY,
    store_name          TEXT NOT NULL,
    timezone            TEXT NOT NULL,
    address_line1       TEXT NOT NULL,
    city                TEXT NOT NULL,
    state               VARCHAR(2) NOT NULL,
    zip                 VARCHAR(10) NOT NULL,
    store_type          TEXT NOT NULL CHECK (store_type IN ('Full-line', 'Outlet', 'Express')),
    operating_open_time TIME NOT NULL,   -- e.g. 06:00 (16h operating window)
    operating_close_time TIME NOT NULL,  -- e.g. 22:00
    trading_open_time   TIME NOT NULL,   -- e.g. 09:00 (customer trading hours)
    trading_close_time  TIME NOT NULL,   -- e.g. 21:00
    created_at          TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS store_zones (
    zone_id             VARCHAR(20) PRIMARY KEY,
    store_id            VARCHAR(10) NOT NULL REFERENCES stores(store_id) ON DELETE RESTRICT,
    zone_name           TEXT NOT NULL,
    zone_type           TEXT NOT NULL CHECK (zone_type IN (
        'sales_floor', 'stockroom', 'receiving_dock', 'fitting_room', 'checkout', 'break_room'
    )),
    capacity_staff      INT CHECK (capacity_staff IS NULL OR capacity_staff >= 0),
    UNIQUE (zone_id, store_id)
);

CREATE TABLE IF NOT EXISTS zone_travel_costs (
    from_zone_id        VARCHAR(20) NOT NULL REFERENCES store_zones(zone_id) ON DELETE RESTRICT,
    to_zone_id          VARCHAR(20) NOT NULL REFERENCES store_zones(zone_id) ON DELETE RESTRICT,
    travel_minutes      INT NOT NULL CHECK (travel_minutes >= 0),
    effective_version   VARCHAR(20) NOT NULL DEFAULT '1.0',
    PRIMARY KEY (from_zone_id, to_zone_id, effective_version)
);

CREATE TABLE IF NOT EXISTS product_master (
    product_id          VARCHAR(30) PRIMARY KEY,
    canonical_sku       VARCHAR(40) NOT NULL UNIQUE,
    parent_style        VARCHAR(40) NOT NULL,
    title               TEXT NOT NULL,
    brand               TEXT NOT NULL,
    department          TEXT NOT NULL CHECK (department IN (
        'electronics', 'apparel_men', 'apparel_women', 'footwear', 'accessories', 'home'
    )),
    color               TEXT NOT NULL,
    size_label          TEXT NOT NULL,
    base_uom            VARCHAR(10) NOT NULL DEFAULT 'EACH' CHECK (base_uom IN ('EACH')),
    unit_cost           NUMERIC(10,2) NOT NULL CHECK (unit_cost >= 0),
    unit_retail_price   NUMERIC(10,2) NOT NULL CHECK (unit_retail_price >= 0),
    gtin                VARCHAR(14),
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS product_uom_conversion (
    conversion_id       SERIAL PRIMARY KEY,
    product_id          VARCHAR(30) NOT NULL REFERENCES product_master(product_id) ON DELETE RESTRICT,
    source_uom          VARCHAR(15) NOT NULL CHECK (source_uom IN ('EACH', 'CASE', 'PACK', 'PALLET')),
    base_uom            VARCHAR(10) NOT NULL DEFAULT 'EACH' CHECK (base_uom = 'EACH'),
    multiplier          INT NOT NULL CHECK (multiplier > 0),
    effective_from      DATE NOT NULL,
    effective_to        DATE,
    UNIQUE (product_id, source_uom, effective_from)
);

CREATE TABLE IF NOT EXISTS source_entity_mapping (
    mapping_id          SERIAL PRIMARY KEY,
    source_system       TEXT NOT NULL CHECK (source_system IN (
        'oms_shopify', 'wms_oracle', 'planner', 'roster', 'inventory_sys', 'sop_sharepoint', 'lp_sys'
    )),
    entity_type         TEXT NOT NULL CHECK (entity_type IN ('store', 'product_variant', 'employee', 'zone')),
    native_id           TEXT NOT NULL,
    scope_key           TEXT NOT NULL DEFAULT 'GLOBAL',
    canonical_id        TEXT NOT NULL,
    effective_from      TIMESTAMPTZ NOT NULL,
    effective_to        TIMESTAMPTZ,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    UNIQUE (source_system, entity_type, native_id, scope_key, effective_from)
);

CREATE INDEX idx_sem_lookup ON source_entity_mapping (source_system, entity_type, native_id) WHERE is_active = TRUE;

-- ----------------------------------------------------------------------------
-- 2. Workforce / Roster (Shifts-Style)
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS roster_employees (
    employee_id         VARCHAR(20) PRIMARY KEY,
    store_id            VARCHAR(10) NOT NULL REFERENCES stores(store_id) ON DELETE RESTRICT,
    first_name          TEXT NOT NULL,
    last_name           TEXT NOT NULL,
    display_name        TEXT NOT NULL,
    email               TEXT NOT NULL CHECK (email LIKE '%@example.invalid'),
    phone               TEXT NOT NULL,
    role                TEXT NOT NULL CHECK (role IN (
        'store_manager', 'shift_lead', 'associate', 'specialist', 'seasonal'
    )),
    employment_type     TEXT NOT NULL CHECK (employment_type IN ('full_time', 'part_time', 'seasonal')),
    max_weekly_minutes  INT NOT NULL CHECK (max_weekly_minutes > 0 AND max_weekly_minutes <= 3600),
    hire_date           DATE NOT NULL,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    photo_url           TEXT,
    created_at          TIMESTAMPTZ NOT NULL,
    UNIQUE (employee_id, store_id)
);

CREATE TABLE IF NOT EXISTS employee_skills (
    employee_id         VARCHAR(20) NOT NULL REFERENCES roster_employees(employee_id) ON DELETE RESTRICT,
    skill_code          VARCHAR(30) NOT NULL CHECK (skill_code IN (
        'CASHIER', 'RECEIVING', 'PICKUP', 'RETURNS', 'FORKLIFT',
        'VISUAL_MERCH', 'ELECTRONICS', 'FITTING_ROOM', 'CUSTOMER_SERVICE', 'LOSS_PREVENTION'
    )),
    skill_name          TEXT NOT NULL,
    proficiency         INT NOT NULL CHECK (proficiency BETWEEN 1 AND 5),
    certified_on        DATE NOT NULL,
    cert_expires        DATE,
    PRIMARY KEY (employee_id, skill_code),
    CHECK (cert_expires IS NULL OR cert_expires >= certified_on)
);

CREATE TABLE IF NOT EXISTS roster_shifts (
    shift_id            VARCHAR(30) PRIMARY KEY,
    store_id            VARCHAR(10) NOT NULL REFERENCES stores(store_id) ON DELETE RESTRICT,
    shift_name          TEXT NOT NULL,
    shift_date          DATE NOT NULL,
    start_time          TIMESTAMPTZ NOT NULL,
    end_time            TIMESTAMPTZ NOT NULL,
    min_headcount       INT NOT NULL CHECK (min_headcount >= 1),
    break_duration_minutes INT NOT NULL CHECK (break_duration_minutes >= 0),
    status              TEXT NOT NULL CHECK (status IN ('draft', 'published', 'active', 'completed')),
    created_at          TIMESTAMPTZ NOT NULL,
    CHECK (start_time < end_time),
    UNIQUE (shift_id, store_id)
);

CREATE TABLE IF NOT EXISTS roster_shift_assignments (
    assignment_id       VARCHAR(30) PRIMARY KEY,
    shift_id            VARCHAR(30) NOT NULL REFERENCES roster_shifts(shift_id) ON DELETE RESTRICT,
    store_id            VARCHAR(10) NOT NULL REFERENCES stores(store_id) ON DELETE RESTRICT,
    employee_id         VARCHAR(20) NOT NULL REFERENCES roster_employees(employee_id) ON DELETE RESTRICT,
    role_during_shift   TEXT NOT NULL CHECK (role_during_shift IN (
        'store_manager', 'shift_lead', 'floor', 'cashier', 'stockroom', 'receiving', 'returns', 'fitting_room', 'pickup'
    )),
    zone_id             VARCHAR(20) NOT NULL,
    planned_start       TIMESTAMPTZ NOT NULL,
    planned_end         TIMESTAMPTZ NOT NULL,
    actual_clock_in     TIMESTAMPTZ,
    actual_clock_out    TIMESTAMPTZ,
    break_start         TIMESTAMPTZ,
    break_end           TIMESTAMPTZ,
    is_paid_break       BOOLEAN NOT NULL DEFAULT FALSE,
    status              TEXT NOT NULL CHECK (status IN (
        'scheduled', 'confirmed', 'active', 'on_break', 'completed', 'no_show', 'called_out', 'swapped'
    )),
    available_minutes   INT NOT NULL CHECK (available_minutes >= 0),
    notes               TEXT,
    source_revision     INT NOT NULL DEFAULT 1,
    created_at          TIMESTAMPTZ NOT NULL,
    FOREIGN KEY (zone_id, store_id) REFERENCES store_zones(zone_id, store_id) ON DELETE RESTRICT,
    FOREIGN KEY (employee_id, store_id) REFERENCES roster_employees(employee_id, store_id) ON DELETE RESTRICT,
    FOREIGN KEY (shift_id, store_id) REFERENCES roster_shifts(shift_id, store_id) ON DELETE RESTRICT,
    CHECK (planned_start < planned_end),
    CHECK (break_start IS NULL OR break_end IS NULL OR break_start < break_end)
);

CREATE TABLE IF NOT EXISTS work_intervals (
    interval_id         VARCHAR(40) PRIMARY KEY,
    employee_id         VARCHAR(20) NOT NULL,
    store_id            VARCHAR(10) NOT NULL,
    work_date           DATE NOT NULL,
    interval_kind       TEXT NOT NULL CHECK (interval_kind IN (
        'scheduled_shift', 'fixed_duty', 'break', 'absence', 'flex', 'actual_clock'
    )),
    start_at            TIMESTAMPTZ NOT NULL,
    end_at              TIMESTAMPTZ NOT NULL,
    is_paid             BOOLEAN NOT NULL DEFAULT TRUE,
    zone_id             VARCHAR(20),
    source_system       TEXT NOT NULL DEFAULT 'roster',
    source_revision     INT NOT NULL DEFAULT 1,
    FOREIGN KEY (employee_id, store_id) REFERENCES roster_employees(employee_id, store_id) ON DELETE RESTRICT,
    FOREIGN KEY (zone_id, store_id) REFERENCES store_zones(zone_id, store_id) ON DELETE RESTRICT,
    CHECK (start_at < end_at)
);

CREATE INDEX idx_wi_emp_date ON work_intervals (employee_id, work_date, start_at);

-- ----------------------------------------------------------------------------
-- 3. OMS · Shopify-Style
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS oms_orders (
    order_id            BIGINT PRIMARY KEY,
    order_name          TEXT NOT NULL,
    native_order_id     TEXT NOT NULL,
    store_id            VARCHAR(10) NOT NULL REFERENCES stores(store_id) ON DELETE RESTRICT,
    customer_first_name TEXT NOT NULL,
    customer_last_name  TEXT NOT NULL,
    customer_email      TEXT NOT NULL CHECK (customer_email LIKE '%@example.invalid'),
    customer_phone      TEXT NOT NULL,
    financial_status    TEXT NOT NULL CHECK (financial_status IN (
        'paid', 'partially_refunded', 'refunded', 'pending'
    )),
    fulfillment_status  TEXT NOT NULL CHECK (fulfillment_status IN (
        'unfulfilled', 'partially_fulfilled', 'fulfilled', 'restocked'
    )),
    subtotal_amount     NUMERIC(10,2) NOT NULL CHECK (subtotal_amount >= 0),
    discount_amount     NUMERIC(10,2) NOT NULL DEFAULT 0.00 CHECK (discount_amount >= 0),
    tax_amount          NUMERIC(10,2) NOT NULL DEFAULT 0.00 CHECK (tax_amount >= 0),
    order_total         NUMERIC(10,2) NOT NULL CHECK (order_total = subtotal_amount - discount_amount + tax_amount),
    currency            VARCHAR(3) NOT NULL DEFAULT 'USD' CHECK (currency = 'USD'),
    tags                TEXT,
    note                TEXT,
    source_name         TEXT NOT NULL CHECK (source_name IN ('web', 'pos', 'mobile_app', 'phone')),
    source_revision     INT NOT NULL DEFAULT 1,
    created_at          TIMESTAMPTZ NOT NULL,
    updated_at          TIMESTAMPTZ NOT NULL,
    cancelled_at        TIMESTAMPTZ,
    cancel_reason       TEXT CHECK (cancel_reason IS NULL OR cancel_reason IN ('customer', 'fraud', 'inventory', 'other')),
    UNIQUE (order_id, store_id),
    UNIQUE (native_order_id, store_id)
);

CREATE TABLE IF NOT EXISTS oms_fulfillment_orders (
    fulfillment_order_id BIGINT PRIMARY KEY,
    order_id            BIGINT NOT NULL,
    store_id            VARCHAR(10) NOT NULL,
    status              TEXT NOT NULL CHECK (status IN (
        'open', 'in_progress', 'closed', 'cancelled', 'incomplete', 'on_hold'
    )),
    delivery_method_type TEXT NOT NULL CHECK (delivery_method_type IN ('pickup', 'local_delivery', 'shipping')),
    assigned_location_name TEXT NOT NULL,
    fulfill_at          TIMESTAMPTZ NOT NULL,
    fulfill_by          TIMESTAMPTZ NOT NULL,
    pickup_ready_at     TIMESTAMPTZ,
    pickup_collected_at TIMESTAMPTZ,
    request_status      TEXT NOT NULL CHECK (request_status IN ('unsubmitted', 'submitted', 'accepted', 'rejected')),
    source_revision     INT NOT NULL DEFAULT 1,
    created_at          TIMESTAMPTZ NOT NULL,
    updated_at          TIMESTAMPTZ NOT NULL,
    FOREIGN KEY (order_id, store_id) REFERENCES oms_orders(order_id, store_id) ON DELETE RESTRICT,
    UNIQUE (fulfillment_order_id, order_id, store_id),
    CHECK (pickup_collected_at IS NULL OR pickup_ready_at IS NOT NULL)
);

CREATE INDEX idx_oms_fo_store_status ON oms_fulfillment_orders (store_id, status, fulfill_by);

CREATE TABLE IF NOT EXISTS oms_order_line_items (
    line_item_id        BIGINT PRIMARY KEY,
    fulfillment_order_id BIGINT NOT NULL,
    order_id            BIGINT NOT NULL,
    store_id            VARCHAR(10) NOT NULL,
    product_id          VARCHAR(30) NOT NULL REFERENCES product_master(product_id) ON DELETE RESTRICT,
    native_sku          TEXT NOT NULL,
    sku                 VARCHAR(40) NOT NULL REFERENCES product_master(canonical_sku) ON DELETE RESTRICT,
    product_title       TEXT NOT NULL,
    variant_title       TEXT NOT NULL,
    quantity            INT NOT NULL CHECK (quantity > 0),
    fulfilled_quantity  INT NOT NULL DEFAULT 0 CHECK (fulfilled_quantity >= 0 AND fulfilled_quantity <= quantity),
    unit_price          NUMERIC(10,2) NOT NULL CHECK (unit_price >= 0),
    line_total          NUMERIC(10,2) NOT NULL CHECK (line_total = unit_price * quantity),
    requires_shipping   BOOLEAN NOT NULL,
    fulfillment_status  TEXT NOT NULL CHECK (fulfillment_status IN ('unfulfilled', 'fulfilled', 'partial', 'cancelled')),
    location_id         TEXT NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL,
    FOREIGN KEY (fulfillment_order_id, order_id, store_id)
        REFERENCES oms_fulfillment_orders(fulfillment_order_id, order_id, store_id) ON DELETE RESTRICT
);

-- ----------------------------------------------------------------------------
-- 4. Receiving · Oracle WMS-Style
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS rcv_shipment_headers (
    shipment_header_id  BIGINT PRIMARY KEY,
    shipment_nbr        VARCHAR(30) NOT NULL UNIQUE,
    company_code        VARCHAR(10) NOT NULL,
    facility_code       VARCHAR(10) NOT NULL REFERENCES stores(store_id) ON DELETE RESTRICT,
    native_facility_code TEXT NOT NULL,
    extern_shipment_nbr VARCHAR(30) NOT NULL,
    vendor_name         TEXT NOT NULL,
    vendor_code         VARCHAR(20) NOT NULL,
    status              TEXT NOT NULL CHECK (status IN (
        'created', 'in_transit', 'at_dock', 'in_receiving', 'received', 'closed', 'cancelled'
    )),
    shipped_date        TIMESTAMPTZ NOT NULL,
    expected_receipt_date TIMESTAMPTZ NOT NULL,
    actual_arrival_date TIMESTAMPTZ,
    receipt_completed_at TIMESTAMPTZ,
    bill_of_lading      VARCHAR(30) NOT NULL,
    carrier_code        VARCHAR(20) NOT NULL,
    mode_of_transport   TEXT NOT NULL CHECK (mode_of_transport IN ('truck', 'parcel', 'ltl')),
    total_cases         INT NOT NULL CHECK (total_cases >= 0),
    total_units         INT NOT NULL CHECK (total_units >= 0),
    dock_door           VARCHAR(10),
    processing_status   TEXT NOT NULL CHECK (processing_status IN ('pending', 'running', 'complete', 'error')),
    receipt_num         VARCHAR(20),
    source_revision     INT NOT NULL DEFAULT 1,
    created_at          TIMESTAMPTZ NOT NULL,
    updated_at          TIMESTAMPTZ NOT NULL
);

CREATE INDEX idx_rcv_hdr_status_eta ON rcv_shipment_headers (facility_code, status, expected_receipt_date);

CREATE TABLE IF NOT EXISTS rcv_shipment_lines (
    shipment_line_id    BIGINT PRIMARY KEY,
    shipment_header_id  BIGINT NOT NULL REFERENCES rcv_shipment_headers(shipment_header_id) ON DELETE RESTRICT,
    store_id            VARCHAR(10) NOT NULL REFERENCES stores(store_id) ON DELETE RESTRICT,
    line_nbr            INT NOT NULL CHECK (line_nbr >= 1),
    product_id          VARCHAR(30) REFERENCES product_master(product_id) ON DELETE RESTRICT,
    native_item_code    TEXT NOT NULL,
    item_code           VARCHAR(40) NOT NULL,
    item_description    TEXT NOT NULL,
    po_nbr              VARCHAR(20) NOT NULL,
    uom                 VARCHAR(15) NOT NULL,
    uom_multiplier      INT NOT NULL DEFAULT 1 CHECK (uom_multiplier > 0),
    quantity_shipped    INT NOT NULL CHECK (quantity_shipped >= 0),
    base_units_expected INT NOT NULL CHECK (base_units_expected = quantity_shipped * uom_multiplier),
    base_units_scanned  INT NOT NULL DEFAULT 0 CHECK (base_units_scanned >= 0),
    base_units_accepted INT NOT NULL DEFAULT 0 CHECK (base_units_accepted >= 0),
    base_units_damaged  INT NOT NULL DEFAULT 0 CHECK (base_units_damaged >= 0),
    base_units_rejected INT NOT NULL DEFAULT 0 CHECK (base_units_rejected >= 0),
    lpn_nbr             VARCHAR(30) NOT NULL,
    container_type      TEXT NOT NULL CHECK (container_type IN ('carton', 'pallet', 'tote')),
    transaction_type    TEXT NOT NULL CHECK (transaction_type IN ('ship', 'receive', 'correct', 'return')),
    shipment_line_status TEXT NOT NULL CHECK (shipment_line_status IN (
        'expected', 'received', 'short', 'over', 'damaged', 'rejected', 'wrong_sku'
    )),
    putaway_zone        VARCHAR(20) NOT NULL,
    received_by         VARCHAR(20),
    received_at         TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL,
    FOREIGN KEY (putaway_zone, store_id) REFERENCES store_zones(zone_id, store_id) ON DELETE RESTRICT,
    FOREIGN KEY (received_by, store_id) REFERENCES roster_employees(employee_id, store_id) ON DELETE RESTRICT,
    CHECK (base_units_accepted + base_units_damaged + base_units_rejected = base_units_scanned),
    UNIQUE (shipment_header_id, line_nbr)
);

-- ----------------------------------------------------------------------------
-- 5. Inventory & Reservations
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS store_inventory (
    inventory_id        SERIAL PRIMARY KEY,
    store_id            VARCHAR(10) NOT NULL REFERENCES stores(store_id) ON DELETE RESTRICT,
    product_id          VARCHAR(30) NOT NULL REFERENCES product_master(product_id) ON DELETE RESTRICT,
    sku                 VARCHAR(40) NOT NULL REFERENCES product_master(canonical_sku) ON DELETE RESTRICT,
    zone_id             VARCHAR(20) NOT NULL,
    floor_sellable      INT NOT NULL DEFAULT 0 CHECK (floor_sellable >= 0),
    backroom_sellable   INT NOT NULL DEFAULT 0 CHECK (backroom_sellable >= 0),
    staged_sellable     INT NOT NULL DEFAULT 0 CHECK (staged_sellable >= 0),
    nonsellable         INT NOT NULL DEFAULT 0 CHECK (nonsellable >= 0),
    active_reserved_sellable INT NOT NULL DEFAULT 0 CHECK (active_reserved_sellable >= 0),
    physical_on_hand    INT GENERATED ALWAYS AS (floor_sellable + backroom_sellable + staged_sellable + nonsellable) STORED,
    sellable_on_hand    INT GENERATED ALWAYS AS (floor_sellable + backroom_sellable + staged_sellable) STORED,
    available_to_promise INT GENERATED ALWAYS AS ((floor_sellable + backroom_sellable + staged_sellable) - active_reserved_sellable) STORED,
    reorder_point       INT NOT NULL DEFAULT 5 CHECK (reorder_point >= 0),
    last_cycle_count_date DATE,
    last_cycle_count_qty INT CHECK (last_cycle_count_qty IS NULL OR last_cycle_count_qty >= 0),
    as_of_time          TIMESTAMPTZ NOT NULL,
    updated_at          TIMESTAMPTZ NOT NULL,
    FOREIGN KEY (zone_id, store_id) REFERENCES store_zones(zone_id, store_id) ON DELETE RESTRICT,
    CHECK (active_reserved_sellable <= floor_sellable + backroom_sellable + staged_sellable),
    UNIQUE (store_id, product_id, zone_id)
);

CREATE INDEX idx_inv_store_sku ON store_inventory (store_id, sku);

CREATE TABLE IF NOT EXISTS inventory_reservations (
    reservation_id      VARCHAR(40) PRIMARY KEY,
    store_id            VARCHAR(10) NOT NULL REFERENCES stores(store_id) ON DELETE RESTRICT,
    product_id          VARCHAR(30) NOT NULL REFERENCES product_master(product_id) ON DELETE RESTRICT,
    zone_id             VARCHAR(20) NOT NULL,
    order_id            BIGINT NOT NULL,
    fulfillment_order_id BIGINT NOT NULL,
    line_item_id        BIGINT NOT NULL REFERENCES oms_order_line_items(line_item_id) ON DELETE RESTRICT,
    quantity            INT NOT NULL CHECK (quantity > 0),
    status              TEXT NOT NULL CHECK (status IN ('active', 'fulfilled', 'released', 'expired')),
    expires_at          TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL,
    updated_at          TIMESTAMPTZ NOT NULL,
    FOREIGN KEY (zone_id, store_id) REFERENCES store_zones(zone_id, store_id) ON DELETE RESTRICT,
    FOREIGN KEY (fulfillment_order_id, order_id, store_id)
        REFERENCES oms_fulfillment_orders(fulfillment_order_id, order_id, store_id) ON DELETE RESTRICT
);

CREATE UNIQUE INDEX uq_active_reservation_line
    ON inventory_reservations (line_item_id) WHERE status = 'active';

CREATE TABLE IF NOT EXISTS inventory_adjustments (
    adjustment_id       SERIAL PRIMARY KEY,
    store_id            VARCHAR(10) NOT NULL REFERENCES stores(store_id) ON DELETE RESTRICT,
    product_id          VARCHAR(30) NOT NULL REFERENCES product_master(product_id) ON DELETE RESTRICT,
    sku                 VARCHAR(40) NOT NULL,
    zone_id             VARCHAR(20) NOT NULL,
    adjustment_type     TEXT NOT NULL CHECK (adjustment_type IN (
        'opening_balance', 'cycle_count', 'receiving', 'damage', 'theft',
        'return', 'transfer', 'markdown', 'correction', 'pickup_collected'
    )),
    source_uom          VARCHAR(15) NOT NULL DEFAULT 'EACH',
    quantity_before     INT NOT NULL CHECK (quantity_before >= 0),
    quantity_change     INT NOT NULL,
    quantity_after      INT NOT NULL CHECK (quantity_after = quantity_before + quantity_change AND quantity_after >= 0),
    reason_code         TEXT NOT NULL,
    reference_type      TEXT NOT NULL,
    reference_id        TEXT NOT NULL,
    adjusted_by         VARCHAR(20) NOT NULL,
    adjusted_at         TIMESTAMPTZ NOT NULL,
    approved_by         VARCHAR(20),
    notes               TEXT,
    FOREIGN KEY (zone_id, store_id) REFERENCES store_zones(zone_id, store_id) ON DELETE RESTRICT,
    FOREIGN KEY (adjusted_by, store_id) REFERENCES roster_employees(employee_id, store_id) ON DELETE RESTRICT,
    FOREIGN KEY (approved_by, store_id) REFERENCES roster_employees(employee_id, store_id) ON DELETE RESTRICT
);

-- ----------------------------------------------------------------------------
-- 6. SOP Library · SharePoint-Style
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS sop_documents (
    version_id          VARCHAR(40) PRIMARY KEY, -- e.g. SOP-PU-001@v2.0
    sop_id              VARCHAR(30) NOT NULL,
    scope_type          TEXT NOT NULL CHECK (scope_type IN ('global', 'store')),
    store_id            VARCHAR(10) REFERENCES stores(store_id) ON DELETE RESTRICT,
    title               TEXT NOT NULL,
    process_area        TEXT NOT NULL CHECK (process_area IN (
        'receiving', 'pickup_fulfillment', 'returns', 'loss_prevention',
        'cash_handling', 'visual_merchandising', 'safety', 'customer_service', 'opening_closing'
    )),
    document_status     TEXT NOT NULL CHECK (document_status IN (
        'draft', 'in_review', 'approved', 'archived', 'superseded'
    )),
    applicable_roles    TEXT[] NOT NULL,
    effective_date      DATE NOT NULL,
    effective_end_date  DATE,
    next_review_date    DATE NOT NULL,
    version_major       INT NOT NULL CHECK (version_major >= 0),
    version_minor       INT NOT NULL CHECK (version_minor >= 0),
    compliance_category TEXT NOT NULL CHECK (compliance_category IN ('internal', 'osha', 'ada', 'pci_dss')),
    author              TEXT NOT NULL,
    approved_by         TEXT,
    approved_at         TIMESTAMPTZ,
    source_uri          TEXT NOT NULL,
    file_path           TEXT NOT NULL,
    content_sha256      VARCHAR(64) NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL,
    updated_at          TIMESTAMPTZ NOT NULL,
    UNIQUE (sop_id, version_id),
    CHECK ((scope_type = 'global' AND store_id IS NULL) OR (scope_type = 'store' AND store_id IS NOT NULL)),
    CHECK (document_status <> 'approved' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL))
);

CREATE INDEX idx_sop_scope_status ON sop_documents (sop_id, document_status, scope_type, store_id);

CREATE TABLE IF NOT EXISTS sop_sections (
    section_id          VARCHAR(50) PRIMARY KEY, -- e.g. SOP-PU-001@v2.0#S01
    sop_id              VARCHAR(30) NOT NULL,
    version_id          VARCHAR(40) NOT NULL,
    section_anchor      VARCHAR(20) NOT NULL,
    section_number      VARCHAR(10) NOT NULL,
    section_title       TEXT NOT NULL,
    body_text           TEXT NOT NULL,
    applicable_roles    TEXT[] NOT NULL,
    keywords            TEXT[] NOT NULL,
    has_checklist       BOOLEAN NOT NULL DEFAULT FALSE,
    checklist_json      JSONB,
    order_index         INT NOT NULL,
    FOREIGN KEY (sop_id, version_id) REFERENCES sop_documents(sop_id, version_id) ON DELETE RESTRICT,
    UNIQUE (version_id, section_anchor)
);

-- ----------------------------------------------------------------------------
-- 7. Policies, Task Board (Planner-Style), Blockers & Publications
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS task_rules (
    rule_id             VARCHAR(30) PRIMARY KEY,
    store_id            VARCHAR(10) NOT NULL REFERENCES stores(store_id) ON DELETE RESTRICT,
    policy_version      VARCHAR(20) NOT NULL DEFAULT '1.0.0',
    rule_name           TEXT NOT NULL,
    rule_description    TEXT NOT NULL,
    rule_type           TEXT NOT NULL CHECK (rule_type IN (
        'deadline_enforcement', 'capacity_protection', 'skill_requirement',
        'priority_escalation', 'break_compliance', 'safety_minimum',
        'compliance_overdue', 'lp_response', 'inventory_variance', 'overtime_warning'
    )),
    is_hard_constraint  BOOLEAN NOT NULL DEFAULT FALSE,
    condition_json      JSONB NOT NULL,
    action_json         JSONB NOT NULL,
    effective_from      DATE NOT NULL,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    priority_order      INT NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS task_board_buckets (
    bucket_id           VARCHAR(20) PRIMARY KEY,
    store_id            VARCHAR(10) NOT NULL REFERENCES stores(store_id) ON DELETE RESTRICT,
    bucket_name         TEXT NOT NULL,
    order_hint          INT NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL,
    UNIQUE (bucket_id, store_id)
);

CREATE TABLE IF NOT EXISTS shift_publications (
    publication_id      VARCHAR(30) PRIMARY KEY,
    store_id            VARCHAR(10) NOT NULL REFERENCES stores(store_id) ON DELETE RESTRICT,
    shift_id            VARCHAR(30) NOT NULL,
    published_by        VARCHAR(20) NOT NULL,
    published_at        TIMESTAMPTZ NOT NULL,
    revision            INT NOT NULL CHECK (revision >= 1),
    task_snapshot       JSONB NOT NULL,
    trigger_event       TEXT NOT NULL CHECK (trigger_event IN (
        'shift_start', 'truck_arrival', 'blocker_escalation', 'manual_replan', 'staffing_change'
    )),
    notes               TEXT,
    status              TEXT NOT NULL CHECK (status IN ('active', 'superseded')),
    idempotency_key     TEXT NOT NULL UNIQUE,
    FOREIGN KEY (shift_id, store_id) REFERENCES roster_shifts(shift_id, store_id) ON DELETE RESTRICT,
    FOREIGN KEY (published_by, store_id) REFERENCES roster_employees(employee_id, store_id) ON DELETE RESTRICT,
    UNIQUE (store_id, revision)
);

CREATE TABLE IF NOT EXISTS source_reference_registry (
    source_type         TEXT NOT NULL CHECK (source_type IN (
        'oms_pickup', 'receiving', 'inventory', 'lp_incident', 'compliance',
        'maintenance', 'visual_merch', 'customer_service', 'handover', 'manual'
    )),
    source_reference_id TEXT NOT NULL,
    store_id            VARCHAR(10) NOT NULL REFERENCES stores(store_id) ON DELETE RESTRICT,
    target_table        TEXT NOT NULL,
    source_system       TEXT NOT NULL,
    source_revision     INT NOT NULL DEFAULT 1,
    PRIMARY KEY (source_type, source_reference_id, store_id)
);

CREATE TABLE IF NOT EXISTS task_board_tasks (
    task_id             VARCHAR(30) PRIMARY KEY,
    native_task_id      TEXT NOT NULL,
    store_id            VARCHAR(10) NOT NULL REFERENCES stores(store_id) ON DELETE RESTRICT,
    bucket_id           VARCHAR(20) NOT NULL,
    title               TEXT NOT NULL,
    description         TEXT NOT NULL,
    status              TEXT NOT NULL CHECK (status IN (
        'not_started', 'in_progress', 'blocked', 'completed', 'cancelled'
    )),
    priority            INT NOT NULL CHECK (priority BETWEEN 1 AND 10),
    original_priority   INT NOT NULL CHECK (original_priority BETWEEN 1 AND 10),
    percent_complete    INT NOT NULL DEFAULT 0 CHECK (percent_complete IN (0, 25, 50, 75, 100)),
    estimated_duration_minutes INT NOT NULL CHECK (estimated_duration_minutes > 0),
    remaining_duration_minutes INT NOT NULL CHECK (remaining_duration_minutes >= 0 AND remaining_duration_minutes <= estimated_duration_minutes),
    required_staff_count INT NOT NULL DEFAULT 1 CHECK (required_staff_count >= 1),
    is_deferrable       BOOLEAN NOT NULL DEFAULT FALSE,
    is_preemptible      BOOLEAN NOT NULL DEFAULT FALSE,
    zone_id             VARCHAR(20) NOT NULL,
    assigned_to         VARCHAR(20),
    assigned_by         VARCHAR(20),
    earliest_start_at   TIMESTAMPTZ NOT NULL,
    original_due_at     TIMESTAMPTZ NOT NULL,
    due_at              TIMESTAMPTZ NOT NULL,
    planned_start_at    TIMESTAMPTZ,
    planned_end_at      TIMESTAMPTZ,
    actual_started_at   TIMESTAMPTZ,
    actual_completed_at TIMESTAMPTZ,
    completed_by        VARCHAR(20),
    source_type         TEXT NOT NULL,
    source_reference_id TEXT NOT NULL,
    applied_categories  TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    checklist_json      JSONB,
    has_blocker         BOOLEAN NOT NULL DEFAULT FALSE,
    blocker_reported_at TIMESTAMPTZ,
    blocker_reason      TEXT,
    sop_id              VARCHAR(30),
    sop_version_id      VARCHAR(40),
    plan_revision       INT NOT NULL DEFAULT 1,
    published_in        VARCHAR(30) REFERENCES shift_publications(publication_id) ON DELETE RESTRICT,
    row_version         INT NOT NULL DEFAULT 1,
    order_hint          TEXT NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL,
    updated_at          TIMESTAMPTZ NOT NULL,
    FOREIGN KEY (bucket_id, store_id) REFERENCES task_board_buckets(bucket_id, store_id) ON DELETE RESTRICT,
    FOREIGN KEY (zone_id, store_id) REFERENCES store_zones(zone_id, store_id) ON DELETE RESTRICT,
    FOREIGN KEY (assigned_to, store_id) REFERENCES roster_employees(employee_id, store_id) ON DELETE RESTRICT,
    FOREIGN KEY (assigned_by, store_id) REFERENCES roster_employees(employee_id, store_id) ON DELETE RESTRICT,
    FOREIGN KEY (completed_by, store_id) REFERENCES roster_employees(employee_id, store_id) ON DELETE RESTRICT,
    FOREIGN KEY (source_type, source_reference_id, store_id)
        REFERENCES source_reference_registry(source_type, source_reference_id, store_id) ON DELETE RESTRICT,
    FOREIGN KEY (sop_id, sop_version_id) REFERENCES sop_documents(sop_id, version_id) ON DELETE RESTRICT,
    CHECK (planned_start_at IS NULL OR planned_end_at IS NULL OR planned_start_at < planned_end_at),
    CHECK (status <> 'completed' OR remaining_duration_minutes = 0),
    CHECK (status <> 'blocked' OR has_blocker = TRUE),
    UNIQUE (task_id, store_id)
);

CREATE INDEX idx_tbt_store_status_due ON task_board_tasks (store_id, status, due_at);

CREATE TABLE IF NOT EXISTS task_skill_requirements (
    task_id             VARCHAR(30) NOT NULL REFERENCES task_board_tasks(task_id) ON DELETE RESTRICT,
    skill_code          VARCHAR(30) NOT NULL CHECK (skill_code IN (
        'CASHIER', 'RECEIVING', 'PICKUP', 'RETURNS', 'FORKLIFT',
        'VISUAL_MERCH', 'ELECTRONICS', 'FITTING_ROOM', 'CUSTOMER_SERVICE', 'LOSS_PREVENTION'
    )),
    min_proficiency     INT NOT NULL DEFAULT 1 CHECK (min_proficiency BETWEEN 1 AND 5),
    require_valid_cert  BOOLEAN NOT NULL DEFAULT TRUE,
    required_count      INT NOT NULL DEFAULT 1 CHECK (required_count >= 1),
    all_workers_must_qualify BOOLEAN NOT NULL DEFAULT TRUE,
    PRIMARY KEY (task_id, skill_code)
);

CREATE TABLE IF NOT EXISTS task_dependencies (
    predecessor_task_id VARCHAR(30) NOT NULL REFERENCES task_board_tasks(task_id) ON DELETE RESTRICT,
    successor_task_id   VARCHAR(30) NOT NULL REFERENCES task_board_tasks(task_id) ON DELETE RESTRICT,
    dependency_type     TEXT NOT NULL DEFAULT 'finish_to_start' CHECK (dependency_type IN ('finish_to_start')),
    PRIMARY KEY (predecessor_task_id, successor_task_id),
    CHECK (predecessor_task_id <> successor_task_id)
);

CREATE TABLE IF NOT EXISTS task_assignments (
    task_assignment_id  VARCHAR(40) PRIMARY KEY,
    task_id             VARCHAR(30) NOT NULL,
    store_id            VARCHAR(10) NOT NULL,
    employee_id         VARCHAR(20) NOT NULL,
    assignment_role     TEXT NOT NULL DEFAULT 'primary',
    planned_start_at    TIMESTAMPTZ NOT NULL,
    planned_end_at      TIMESTAMPTZ NOT NULL,
    actual_start_at     TIMESTAMPTZ,
    actual_end_at       TIMESTAMPTZ,
    assignment_state    TEXT NOT NULL CHECK (assignment_state IN ('planned', 'active', 'completed', 'cancelled', 'deferred')),
    plan_revision       INT NOT NULL DEFAULT 1,
    FOREIGN KEY (task_id, store_id) REFERENCES task_board_tasks(task_id, store_id) ON DELETE RESTRICT,
    FOREIGN KEY (employee_id, store_id) REFERENCES roster_employees(employee_id, store_id) ON DELETE RESTRICT,
    CHECK (planned_start_at < planned_end_at)
);

CREATE TABLE IF NOT EXISTS task_blockers (
    blocker_id          VARCHAR(30) PRIMARY KEY,
    task_id             VARCHAR(30) NOT NULL,
    store_id            VARCHAR(10) NOT NULL,
    plan_revision       INT NOT NULL,
    reported_by         VARCHAR(20) NOT NULL,
    reported_at         TIMESTAMPTZ NOT NULL,
    blocker_type        TEXT NOT NULL CHECK (blocker_type IN (
        'item_not_found', 'equipment_down', 'missing_sop', 'staffing',
        'safety_hazard', 'customer_escalation', 'system_error', 'other'
    )),
    description         TEXT NOT NULL,
    severity            TEXT NOT NULL CHECK (severity IN ('critical', 'high', 'medium', 'low')),
    resolution_status   TEXT NOT NULL CHECK (resolution_status IN (
        'open', 'acknowledged', 'in_progress', 'resolved', 'escalated'
    )),
    resolved_by         VARCHAR(20),
    resolved_at         TIMESTAMPTZ,
    resolution_notes    TEXT,
    visible_to_lead     BOOLEAN NOT NULL DEFAULT TRUE,
    FOREIGN KEY (task_id, store_id) REFERENCES task_board_tasks(task_id, store_id) ON DELETE RESTRICT,
    FOREIGN KEY (reported_by, store_id) REFERENCES roster_employees(employee_id, store_id) ON DELETE RESTRICT,
    FOREIGN KEY (resolved_by, store_id) REFERENCES roster_employees(employee_id, store_id) ON DELETE RESTRICT
);

-- ----------------------------------------------------------------------------
-- 8. Loss Prevention (P1)
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS lp_incidents (
    incident_id         VARCHAR(30) PRIMARY KEY,
    store_id            VARCHAR(10) NOT NULL REFERENCES stores(store_id) ON DELETE RESTRICT,
    incident_type       TEXT NOT NULL CHECK (incident_type IN (
        'eas_alarm', 'fitting_room_shortage', 'suspicious_transaction',
        'void_spike', 'cash_variance', 'external_theft', 'orc_alert'
    )),
    severity            TEXT NOT NULL CHECK (severity IN ('critical', 'high', 'medium', 'low')),
    zone_id             VARCHAR(20) NOT NULL,
    reported_by         VARCHAR(20) NOT NULL,
    reported_at         TIMESTAMPTZ NOT NULL,
    description         TEXT NOT NULL,
    items_involved      JSONB,
    status              TEXT NOT NULL CHECK (status IN ('reported', 'investigating', 'resolved', 'escalated', 'closed')),
    assigned_to         VARCHAR(20),
    resolution          TEXT,
    task_id             VARCHAR(30),
    police_report_nbr   TEXT,
    resolved_at         TIMESTAMPTZ,
    FOREIGN KEY (zone_id, store_id) REFERENCES store_zones(zone_id, store_id) ON DELETE RESTRICT,
    FOREIGN KEY (reported_by, store_id) REFERENCES roster_employees(employee_id, store_id) ON DELETE RESTRICT,
    FOREIGN KEY (assigned_to, store_id) REFERENCES roster_employees(employee_id, store_id) ON DELETE RESTRICT,
    FOREIGN KEY (task_id, store_id) REFERENCES task_board_tasks(task_id, store_id) ON DELETE RESTRICT
);

-- ----------------------------------------------------------------------------
-- 9. Ingestion, Replay, Versioning & Quarantine
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS replay_runs (
    run_id              VARCHAR(40) PRIMARY KEY,
    scenario_id         TEXT NOT NULL,
    generator_seed      INT NOT NULL,
    scenario_clock      TIMESTAMPTZ NOT NULL,
    fixture_hash        VARCHAR(64) NOT NULL,
    snapshot_version    INT NOT NULL DEFAULT 1,
    event_cursor        TEXT,
    run_status          TEXT NOT NULL CHECK (run_status IN ('running', 'completed', 'failed')),
    started_at          TIMESTAMPTZ NOT NULL,
    completed_at        TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS source_heartbeats (
    source_system       TEXT NOT NULL,
    store_id            VARCHAR(10) NOT NULL REFERENCES stores(store_id) ON DELETE RESTRICT,
    last_observed_at    TIMESTAMPTZ NOT NULL,
    freshness_threshold_minutes INT NOT NULL DEFAULT 10,
    PRIMARY KEY (source_system, store_id)
);

CREATE TABLE IF NOT EXISTS source_event_log (
    log_id              SERIAL PRIMARY KEY,
    run_id              VARCHAR(40) REFERENCES replay_runs(run_id) ON DELETE RESTRICT,
    contract_version    VARCHAR(10) NOT NULL,
    event_id            TEXT NOT NULL,
    source_system       TEXT NOT NULL,
    source_entity_type  TEXT NOT NULL,
    source_record_id    TEXT NOT NULL,
    native_store_id     TEXT NOT NULL,
    event_type          TEXT NOT NULL,
    source_revision     INT NOT NULL,
    event_time          TIMESTAMPTZ NOT NULL,
    available_at        TIMESTAMPTZ NOT NULL,
    ingested_at         TIMESTAMPTZ NOT NULL,
    correlation_id      TEXT,
    payload             JSONB NOT NULL,
    checksum            VARCHAR(64) NOT NULL,
    adapter_version     VARCHAR(20) NOT NULL,
    outcome             TEXT NOT NULL CHECK (outcome IN ('accepted', 'noop_duplicate', 'quarantined', 'stale_ignored')),
    UNIQUE (source_system, event_id)
);

CREATE TABLE IF NOT EXISTS ingestion_rejections (
    rejection_id        SERIAL PRIMARY KEY,
    run_id              VARCHAR(40) REFERENCES replay_runs(run_id) ON DELETE RESTRICT,
    event_id            TEXT NOT NULL,
    source_system       TEXT NOT NULL,
    source_entity_type  TEXT NOT NULL,
    source_record_id    TEXT NOT NULL,
    source_revision     INT,
    rejection_reason    TEXT NOT NULL,
    raw_payload         JSONB NOT NULL,
    rejected_at         TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS source_data_versions (
    version_id          SERIAL PRIMARY KEY,
    run_id              VARCHAR(40) REFERENCES replay_runs(run_id) ON DELETE RESTRICT,
    source_system       TEXT NOT NULL,
    source_entity_type  TEXT NOT NULL,
    source_record_id    TEXT NOT NULL,
    canonical_entity_id TEXT NOT NULL,
    store_id            VARCHAR(10) NOT NULL REFERENCES stores(store_id) ON DELETE RESTRICT,
    record_payload      JSONB NOT NULL,
    revision            INT NOT NULL,
    event_time          TIMESTAMPTZ NOT NULL,
    available_at        TIMESTAMPTZ NOT NULL,
    ingested_at         TIMESTAMPTZ NOT NULL,
    checksum            VARCHAR(64) NOT NULL,
    is_current          BOOLEAN NOT NULL DEFAULT TRUE,
    UNIQUE (source_system, source_entity_type, source_record_id, revision)
);

CREATE UNIQUE INDEX uq_sdv_current
    ON source_data_versions (source_system, source_entity_type, source_record_id)
    WHERE is_current = TRUE;

-- ----------------------------------------------------------------------------
-- 10. Phase 2 Runtime & Audit Contracts (Empty for Target Scenario)
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS decision_proposals (
    proposal_id         VARCHAR(40) PRIMARY KEY,
    run_id              VARCHAR(40) REFERENCES replay_runs(run_id) ON DELETE RESTRICT,
    store_id            VARCHAR(10) NOT NULL REFERENCES stores(store_id) ON DELETE RESTRICT,
    trigger_event_id    TEXT NOT NULL,
    snapshot_version    INT NOT NULL,
    policy_version      VARCHAR(20) NOT NULL,
    generated_at        TIMESTAMPTZ NOT NULL,
    is_feasible         BOOLEAN NOT NULL,
    baseline_metrics    JSONB NOT NULL,
    alternatives        JSONB NOT NULL,
    recommended_changes JSONB NOT NULL,
    assumptions         JSONB NOT NULL,
    evidence_refs       JSONB NOT NULL,
    lifecycle_status    TEXT NOT NULL CHECK (lifecycle_status IN (
        'proposed', 'approved', 'rejected', 'superseded', 'expired'
    ))
);

CREATE TABLE IF NOT EXISTS decision_actions (
    action_id           VARCHAR(40) PRIMARY KEY,
    proposal_id         VARCHAR(40) NOT NULL REFERENCES decision_proposals(proposal_id) ON DELETE RESTRICT,
    store_id            VARCHAR(10) NOT NULL REFERENCES stores(store_id) ON DELETE RESTRICT,
    actor_id            VARCHAR(20) NOT NULL,
    actor_role          TEXT NOT NULL,
    action_type         TEXT NOT NULL CHECK (action_type IN ('approve', 'reject', 'modify_and_approve')),
    expected_revision   INT NOT NULL,
    reason_code         TEXT NOT NULL,
    notes               TEXT,
    idempotency_key     TEXT NOT NULL UNIQUE,
    acted_at            TIMESTAMPTZ NOT NULL,
    FOREIGN KEY (actor_id, store_id) REFERENCES roster_employees(employee_id, store_id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS rule_execution_log (
    execution_id        SERIAL PRIMARY KEY,
    rule_id             VARCHAR(30) NOT NULL REFERENCES task_rules(rule_id) ON DELETE RESTRICT,
    policy_version      VARCHAR(20) NOT NULL DEFAULT '1.0.0',
    store_id            VARCHAR(10) NOT NULL REFERENCES stores(store_id) ON DELETE RESTRICT,
    triggered_at        TIMESTAMPTZ NOT NULL,
    trigger_event_type  TEXT NOT NULL,
    trigger_source_id   TEXT NOT NULL,
    evaluated_outcome   TEXT NOT NULL CHECK (evaluated_outcome IN ('triggered', 'not_triggered', 'blocked')),
    reason_code         TEXT NOT NULL,
    proposal_id         VARCHAR(40) REFERENCES decision_proposals(proposal_id) ON DELETE RESTRICT,
    tasks_affected      TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    changes_proposed    JSONB NOT NULL,
    changes_applied     JSONB,
    proposed_to         VARCHAR(20),
    approved            BOOLEAN,
    approved_at         TIMESTAMPTZ,
    FOREIGN KEY (proposed_to, store_id) REFERENCES roster_employees(employee_id, store_id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS lumix_interactions (
    interaction_id      SERIAL PRIMARY KEY,
    store_id            VARCHAR(10) NOT NULL REFERENCES stores(store_id) ON DELETE RESTRICT,
    asked_by            VARCHAR(20) NOT NULL,
    role                TEXT NOT NULL CHECK (role IN ('store_manager', 'shift_lead', 'associate')),
    question            TEXT NOT NULL,
    context_task_id     VARCHAR(30),
    response_summary    TEXT NOT NULL,
    evidence_sources    JSONB NOT NULL,
    tool_calls          JSONB NOT NULL,
    model_id            TEXT,
    trace_id            TEXT,
    asked_at            TIMESTAMPTZ NOT NULL,
    response_at         TIMESTAMPTZ NOT NULL,
    FOREIGN KEY (asked_by, store_id) REFERENCES roster_employees(employee_id, store_id) ON DELETE RESTRICT,
    FOREIGN KEY (context_task_id, store_id) REFERENCES task_board_tasks(task_id, store_id) ON DELETE RESTRICT
);
