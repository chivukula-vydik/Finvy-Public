from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from api.db import ConditionalOrder, Stock, User, get_db
from api.market import get_live_price
from api.schemas import OrderCreate
from api.security import require_owner

router = APIRouter()

# ═══════════════════════════════════════════════════════════════════════════════
#  CONDITIONAL ORDER ROUTES
# ═══════════════════════════════════════════════════════════════════════════════

@router.post("/api/orders/{email}/create", dependencies=[Depends(require_owner)])
def create_order(email: str, body: OrderCreate, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, "User not found")
    if body.order_type not in ("stop_loss", "target_sell", "limit_buy"):
        raise HTTPException(400, "order_type must be stop_loss, target_sell, or limit_buy")
    if body.qty <= 0:
        raise HTTPException(400, "qty must be positive")

    norm = body.ticker.upper()
    if not norm.endswith(".NS") and not norm.endswith(".BO"):
        norm = norm + ".NS"
    curr = get_live_price(norm, 0.0)

    if body.order_type in ("stop_loss", "target_sell"):
        holding = db.query(Stock).filter(Stock.owner_id == user.id, Stock.ticker == norm).first()
        if not holding:
            raise HTTPException(400, f"You don't hold {norm}")
        if body.qty > holding.qty:
            raise HTTPException(400, f"You only hold {holding.qty} of {norm}")

    order = ConditionalOrder(
        user_id=user.id, ticker=norm, order_type=body.order_type,
        trigger_price=body.trigger_price, qty=body.qty,
        notes=body.notes, created_via=body.created_via, status="active",
    )
    db.add(order)
    db.flush()

    if body.paired_order and body.order_type in ("stop_loss", "target_sell"):
        p = body.paired_order
        sibling = ConditionalOrder(
            user_id=user.id, ticker=norm,
            order_type=p.get("order_type", "target_sell" if body.order_type == "stop_loss" else "stop_loss"),
            trigger_price=p["trigger_price"], qty=p.get("qty", body.qty),
            notes=f"OCO pair with #{order.id}", created_via=body.created_via,
            status="active", paired_id=order.id,
        )
        db.add(sibling)
        db.flush()
        order.paired_id = sibling.id

    db.commit()
    return {
        "status": "created", "order_id": order.id,
        "ticker": norm, "order_type": body.order_type,
        "trigger_price": body.trigger_price, "qty": body.qty,
        "current_price": curr,
    }


@router.get("/api/orders/{email}", dependencies=[Depends(require_owner)])
def get_orders(email: str, status: str = "active", db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, "User not found")
    query = db.query(ConditionalOrder).filter(ConditionalOrder.user_id == user.id)
    if status != "all":
        query = query.filter(ConditionalOrder.status == status)
    orders = query.order_by(ConditionalOrder.created_at.desc()).all()
    return [{
        "id": o.id, "ticker": o.ticker, "order_type": o.order_type,
        "trigger_price": o.trigger_price, "qty": o.qty, "status": o.status,
        "paired_id": o.paired_id, "notes": o.notes, "created_via": o.created_via,
        "created_at": o.created_at.isoformat() if o.created_at else None,
        "triggered_at": o.triggered_at.isoformat() if o.triggered_at else None,
        "trigger_price_actual": o.trigger_price_actual, "pnl": o.pnl,
    } for o in orders]


@router.delete("/api/orders/{email}/{order_id}", dependencies=[Depends(require_owner)])
def cancel_order_endpoint(email: str, order_id: int, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, "User not found")
    order = db.query(ConditionalOrder).filter(
        ConditionalOrder.id == order_id,
        ConditionalOrder.user_id == user.id,
        ConditionalOrder.status == "active",
    ).first()
    if not order:
        raise HTTPException(404, "Active order not found")
    order.status = "cancelled"
    if order.paired_id:
        sibling = db.query(ConditionalOrder).filter(
            ConditionalOrder.id == order.paired_id,
            ConditionalOrder.status == "active",
        ).first()
        if sibling:
            sibling.status = "cancelled"
    db.commit()
    return {"status": "cancelled", "order_id": order_id}
