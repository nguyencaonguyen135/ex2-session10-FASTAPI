from datetime import datetime, timezone
from typing import Any, Optional
from fastapi import FastAPI, Request, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, Column, Integer, String
from sqlalchemy.orm import declarative_base, sessionmaker

# Config Database Connection
DATABASE_URL = "mysql+pymysql://root:password@localhost:3306/ecommerce_db"
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# ORM Model
class OrderModel(Base):
    __tablename__ = "orders"
    id = Column(Integer, primary_key=True)
    customer_name = Column(String(100))
    total_price = Column(Integer)

app = FastAPI(title="E-commerce Order API")

# ==========================================
# UTILS & UNIFIED ENVELOPE CONFIG
# ==========================================
def get_iso_timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def build_unified_envelope(
    status_code: int, 
    message: str, 
    data: Any = None, 
    error: Optional[str] = None, 
    path: str = ""
) -> dict:
    """Đảm bảo cấu trúc đầu ra đồng nhất đúng 6 trường bắt buộc theo quy chuẩn."""
    return {
        "statusCode": status_code,
        "message": message,
        "data": data,
        "error": error,
        "timestamp": get_iso_timestamp(),
        "path": path
    }

# ==========================================
# GLOBAL EXCEPTION HANDLERS (Bảo mật OWASP A05)
# ==========================================
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    message = exc.detail.get("message", str(exc.detail)) if isinstance(exc.detail, dict) else str(exc.detail)
    error_code = exc.detail.get("error", "ERR-ORDER-ERROR") if isinstance(exc.detail, dict) else "ERR-BAD-REQUEST"
    
    envelope = build_unified_envelope(
        status_code=exc.status_code,
        message=message,
        data=None,
        error=error_code,
        path=request.url.path
    )
    return JSONResponse(status_code=exc.status_code, content=envelope)

@app.exception_handler(Exception)
async def global_runtime_exception_handler(request: Request, exc: Exception):
    """Bẫy lỗi toàn cục - Triệt tiêu Stack Trace thô rò rỉ mã nguồn"""
    envelope = build_unified_envelope(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        message="Hệ thống gặp sự cố xử lý dữ liệu. Vui lòng thử lại sau!",
        data=None,
        error=f"ERR-SYS-500: Internal Database or Server Error ({type(exc).__name__})",
        path=request.url.path
    )
    return JSONResponse(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, content=envelope)

# ==========================================
# ENDPOINT XỬ LÝ AN TOÀN
# ==========================================
@app.get("/orders/{order_id}")
def get_order_detail(request: Request, order_id: int):
    db = SessionLocal()
    try:
        # Thay thế .one() bằng .first() để tránh tự động ném Exception khi không có bản ghi
        order = db.query(OrderModel).filter(OrderModel.id == order_id).first()
        
        # Biện pháp xử lý lỗi chủ động, an toàn và sạch sẽ
        if not order:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "message": f"Lỗi: Không tìm thấy thông tin đơn hàng có mã {order_id}!",
                    "error": "ERR-ORDER-02: Target resource not found in ecommerce_db.orders table."
                }
            )
            
        # Trả về kết quả thành công được đóng gói chỉn chu
        order_data = {
            "id": order.id, 
            "customer_name": order.customer_name,
            "total_price": order.total_price
        }
        return build_unified_envelope(
            status_code=status.HTTP_200_OK,
            message="Lấy thông tin chi tiết đơn hàng thành công!",
            data=order_data,
            path=request.url.path
        )
        
    finally:
        db.close() # Luôn luôn đóng session để giải phóng tài nguyên connection pool