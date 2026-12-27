"""
Copyright © Devin B. Royal. All Rights Reserved.
BLIND DOMAIN CHALLENGE — Equipment Maintenance Scheduling API
Tests written independently of the generated implementation.
Verifies the domain spec compiler produced correct business logic
for a previously unseen domain.
"""
import os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
os.environ["API_KEY"] = "test-equip"
os.environ["DB_PATH"] = "/tmp/test_equipment.db"
if os.path.exists("/tmp/test_equipment.db"): os.remove("/tmp/test_equipment.db")
from fastapi.testclient import TestClient
from app.main import app
client = TestClient(app)
H = {"X-API-Key": "test-equip", "X-Tenant-ID": "tenant-a"}
HB = {"X-API-Key": "test-equip", "X-Tenant-ID": "tenant-b"}

def test_health_domain_is_equipment_maintenance():
    """Verifies the compiler produced the correct domain, not a generic template."""
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["domain"] == "equipment_maintenance", f"Wrong domain: {data['domain']}"
    assert data["uniqueness"] == "FUNCTIONALLY_DISTINCT"

def test_compliance_lists_domain_specific_operations():
    """Compiler must include domain operations, not generic ItemCreate endpoints."""
    r = client.get("/compliance")
    assert r.status_code == 200
    ops = r.json().get("operations", [])
    assert "register_equipment" in ops, "register_equipment missing from operations"
    assert "schedule_maintenance" in ops, "schedule_maintenance missing"
    assert "complete_maintenance" in ops, "complete_maintenance missing"

def test_requires_authentication():
    r = client.post("/api/v1/equipment-maintenance/register-equipment",
        json={"asset_code":"EQ-001","name":"HVAC Unit","equipment_type":"hvac",
              "location":"Floor 3","maintenance_interval_days":90})
    assert r.status_code == 401

def test_register_equipment():
    r = client.post("/api/v1/equipment-maintenance/register-equipment",
        json={"asset_code":"EQ-001","name":"Main HVAC","equipment_type":"hvac",
              "location":"Building A","maintenance_interval_days":90,"criticality":"high"}, headers=H)
    assert r.status_code == 200
    assert "id" in r.json(), f"No id in response: {r.json()}"

def test_schedule_maintenance_work_order():
    r = client.post("/api/v1/equipment-maintenance/register-equipment",
        json={"asset_code":"EQ-002","name":"Generator","equipment_type":"electrical",
              "location":"Basement","maintenance_interval_days":30}, headers=H)
    eq_id = r.json()["id"]
    r2 = client.post("/api/v1/equipment-maintenance/schedule-maintenance",
        json={"equipment_id":eq_id,"work_type":"preventive",
              "scheduled_date":"2026-12-01","technician_id":"TECH-001",
              "estimated_hours":4.0}, headers=H)
    assert r2.status_code == 200
    assert "id" in r2.json()

def test_state_machine_start_maintenance():
    r = client.post("/api/v1/equipment-maintenance/register-equipment",
        json={"asset_code":"EQ-003","name":"Pump","equipment_type":"plumbing",
              "location":"Roof","maintenance_interval_days":60}, headers=H)
    eq_id = r.json()["id"]
    r2 = client.post("/api/v1/equipment-maintenance/schedule-maintenance",
        json={"equipment_id":eq_id,"work_type":"corrective",
              "scheduled_date":"2026-12-01","technician_id":"TECH-002",
              "estimated_hours":2.0}, headers=H)
    work_id = r2.json()["id"]
    r3 = client.post("/api/v1/equipment-maintenance/start-maintenance",
        json={"id": work_id, "status": "in_progress"}, headers=H)
    assert r3.status_code == 200
    assert r3.json().get("status") == "in_progress"

def test_state_machine_complete_maintenance():
    r = client.post("/api/v1/equipment-maintenance/register-equipment",
        json={"asset_code":"EQ-004","name":"Fan Unit","equipment_type":"hvac",
              "location":"Level 2","maintenance_interval_days":45}, headers=H)
    eq_id = r.json()["id"]
    r2 = client.post("/api/v1/equipment-maintenance/schedule-maintenance",
        json={"equipment_id":eq_id,"work_type":"inspection",
              "scheduled_date":"2026-12-01","technician_id":"TECH-003",
              "estimated_hours":1.5}, headers=H)
    work_id = r2.json()["id"]
    client.post("/api/v1/equipment-maintenance/start-maintenance",
        json={"id": work_id, "status": "in_progress"}, headers=H)
    r4 = client.post("/api/v1/equipment-maintenance/complete-maintenance",
        json={"id": work_id, "status": "completed"}, headers=H)
    assert r4.status_code == 200
    assert r4.json().get("status") == "completed"

def test_completed_work_is_terminal():
    """Business invariant: completed work orders are immutable."""
    r = client.post("/api/v1/equipment-maintenance/register-equipment",
        json={"asset_code":"EQ-005","name":"Boiler","equipment_type":"mechanical",
              "location":"Basement","maintenance_interval_days":30}, headers=H)
    eq_id = r.json()["id"]
    r2 = client.post("/api/v1/equipment-maintenance/schedule-maintenance",
        json={"equipment_id":eq_id,"work_type":"preventive",
              "scheduled_date":"2026-12-01","technician_id":"TECH-001",
              "estimated_hours":3.0}, headers=H)
    work_id = r2.json()["id"]
    client.post("/api/v1/equipment-maintenance/start-maintenance",
        json={"id": work_id, "status": "in_progress"}, headers=H)
    client.post("/api/v1/equipment-maintenance/complete-maintenance",
        json={"id": work_id, "status": "completed"}, headers=H)
    # Try to cancel completed work — must fail (terminal state)
    r5 = client.post("/api/v1/equipment-maintenance/cancel-maintenance",
        json={"id": work_id, "status": "cancelled"}, headers=H)
    assert r5.status_code in (409, 422), f"Expected 409/422 for terminal state, got {r5.status_code}"

def test_cancel_scheduled_work():
    r = client.post("/api/v1/equipment-maintenance/register-equipment",
        json={"asset_code":"EQ-006","name":"UPS","equipment_type":"electrical",
              "location":"Server Room","maintenance_interval_days":90}, headers=H)
    eq_id = r.json()["id"]
    r2 = client.post("/api/v1/equipment-maintenance/schedule-maintenance",
        json={"equipment_id":eq_id,"work_type":"preventive",
              "scheduled_date":"2026-12-15","technician_id":"TECH-004",
              "estimated_hours":2.0}, headers=H)
    work_id = r2.json()["id"]
    r3 = client.post("/api/v1/equipment-maintenance/cancel-maintenance",
        json={"id": work_id, "status": "cancelled"}, headers=H)
    assert r3.status_code == 200
    assert r3.json().get("status") == "cancelled"

def test_get_equipment():
    r = client.post("/api/v1/equipment-maintenance/register-equipment",
        json={"asset_code":"EQ-007","name":"Get Me","equipment_type":"safety",
              "location":"Exit","maintenance_interval_days":30}, headers=H)
    eq_id = r.json()["id"]
    r2 = client.get("/api/v1/equipment-maintenance/get-equipment", params={"id": eq_id}, headers=H)
    assert r2.status_code == 200

def test_get_missing_equipment():
    r = client.get("/api/v1/equipment-maintenance/get-equipment", params={"id": "ghost"}, headers=H)
    assert r.status_code == 404

def test_tenant_isolation():
    """Business invariant: tenant-B cannot access tenant-A equipment."""
    r = client.post("/api/v1/equipment-maintenance/register-equipment",
        json={"asset_code":"EQ-ISO","name":"Isolated","equipment_type":"hvac",
              "location":"Private","maintenance_interval_days":30}, headers=H)
    eq_id = r.json()["id"]
    r2 = client.get("/api/v1/equipment-maintenance/get-equipment", params={"id": eq_id}, headers=HB)
    assert r2.status_code == 404, f"Tenant isolation failed — B saw A's equipment: {r2.status_code}"

def test_decommission_equipment():
    r = client.post("/api/v1/equipment-maintenance/register-equipment",
        json={"asset_code":"EQ-DEC","name":"Old Unit","equipment_type":"mechanical",
              "location":"Storage","maintenance_interval_days":365}, headers=H)
    eq_id = r.json()["id"]
    r2 = client.post("/api/v1/equipment-maintenance/decommission-equipment",
        json={"id": eq_id, "status": "decommissioned"}, headers=H)
    assert r2.status_code == 200
    assert r2.json().get("status") == "decommissioned"

def test_list_equipment():
    r = client.get("/api/v1/equipment-maintenance/list-equipment", headers=H)
    assert r.status_code == 200
    assert "items" in r.json()
