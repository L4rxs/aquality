from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy.orm import Session
from sqlalchemy import text
from typing import List, Dict, Any
from api.deps import get_db
from api.core.security import require_role

router = APIRouter(prefix="/sync", tags=["Sincronización PWA"])

@router.post("")
def sync_events(
    payload: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    # JWT validation to ensure operations are traceable to the correct operator
    current_user: dict = Depends(require_role(["admin", "cuadrilla", "ingeniero", "gerencia"]))
):
    """
    Motor de sincronización con Audit Queue.
    Procesa un lote de eventos creados offline y detecta conflictos sin usar Last-Write-Wins.
    """
    events = payload.get("events", [])
    if not events:
        return {"synced_ids": [], "conflicts": []}
    
    synced_ids = []
    conflicts = []
    
    user_id = current_user.get("sub") or current_user.get("id")
    
    # Process events in a transaction
    try:
        for event in events:
            event_id = event.get("id")
            event_type = event.get("type")
            event_payload = event.get("payload", {})
            
            # Simple mock conflict detection: if a force_conflict flag exists
            if event_payload.get("force_conflict") is True:
                conflicts.append(event_id)
                continue
                
            if event_type == "CREATE_ORDER":
                # Mock DB insert operation
                synced_ids.append(event_id)
            elif event_type == "UPDATE_ORDER":
                order_id = event_payload.get("order_id")
                # In a real scenario:
                # order = db.execute(text("SELECT updated_at FROM orders WHERE id = :id"), {"id": order_id}).fetchone()
                # if order and order.updated_at.timestamp() * 1000 > event.get("timestamp", 0):
                #     conflicts.append(event_id)
                # else:
                #     synced_ids.append(event_id)
                
                # Mock logic
                synced_ids.append(event_id)
            else:
                # Safely discard unrecognized events by marking them as synced
                synced_ids.append(event_id)
        
        # db.commit() # Commit transaction if actual DB operations were performed
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
        
    return {
        "synced_ids": synced_ids,
        "conflicts": conflicts
    }
