"""模拟后端微服务 — 提供订单、库存、商品、物流等模拟数据。"""

from __future__ import annotations

from datetime import datetime, timedelta


# ---------------------------------------------------------------------------
# 模拟订单数据
# ---------------------------------------------------------------------------

MOCK_ORDERS: dict[str, dict] = {
    "ORD-20240301-001": {
        "order_id": "ORD-20240301-001",
        "customer_phone": "138****6789",
        "status": "已发货",
        "items": [
            {"product_id": "P1001", "name": "iPhone 15 Pro Max 256GB", "quantity": 1, "price": 9999.0},
        ],
        "total_amount": 9999.0,
        "created_at": "2024-03-01 10:23:45",
        "payment_method": "微信支付",
        "shipping_info": {
            "carrier": "顺丰速运",
            "tracking_number": "SF1234567890",
            "estimated_delivery": "2024-03-04",
        },
    },
    "ORD-20240302-002": {
        "order_id": "ORD-20240302-002",
        "customer_phone": "139****1234",
        "status": "待发货",
        "items": [
            {"product_id": "P2001", "name": "MacBook Pro 14英寸 M3 Pro", "quantity": 1, "price": 14999.0},
            {"product_id": "P3005", "name": "Apple Magic Mouse", "quantity": 1, "price": 599.0},
        ],
        "total_amount": 15598.0,
        "created_at": "2024-03-02 14:05:12",
        "payment_method": "支付宝",
        "shipping_info": None,
    },
    "ORD-20240228-003": {
        "order_id": "ORD-20240228-003",
        "customer_phone": "136****5678",
        "status": "已完成",
        "items": [
            {"product_id": "P4001", "name": "戴森 V15 无线吸尘器", "quantity": 1, "price": 4990.0},
        ],
        "total_amount": 4990.0,
        "created_at": "2024-02-28 09:15:30",
        "payment_method": "银行卡",
        "shipping_info": {
            "carrier": "京东物流",
            "tracking_number": "JD9876543210",
            "estimated_delivery": "2024-03-02",
        },
    },
    "ORD-20240305-004": {
        "order_id": "ORD-20240305-004",
        "customer_phone": "137****4321",
        "status": "已取消",
        "items": [
            {"product_id": "P1002", "name": "Samsung Galaxy S24 Ultra", "quantity": 1, "price": 9699.0},
        ],
        "total_amount": 9699.0,
        "created_at": "2024-03-05 16:42:00",
        "payment_method": "微信支付",
        "shipping_info": None,
    },
    "ORD-20240310-005": {
        "order_id": "ORD-20240310-005",
        "customer_phone": "135****8888",
        "status": "配送中",
        "items": [
            {"product_id": "P5001", "name": "索尼 WH-1000XM5 降噪耳机", "quantity": 1, "price": 2499.0},
            {"product_id": "P5002", "name": "索尼 WF-1000XM5 真无线耳机", "quantity": 1, "price": 1999.0},
        ],
        "total_amount": 4498.0,
        "created_at": "2024-03-10 11:30:00",
        "payment_method": "花呗",
        "shipping_info": {
            "carrier": "中通快递",
            "tracking_number": "ZT2024031012345",
            "estimated_delivery": "2024-03-13",
        },
    },
}


# ---------------------------------------------------------------------------
# 模拟库存数据
# ---------------------------------------------------------------------------

MOCK_INVENTORY: dict[str, dict] = {
    "P1001": {
        "product_id": "P1001",
        "product_name": "iPhone 15 Pro Max 256GB",
        "total_stock": 580,
        "available_stock": 342,
        "reserved_stock": 238,
        "stores": [
            {"store_id": "S01", "store_name": "北京旗舰店", "stock": 120},
            {"store_id": "S02", "store_name": "上海旗舰店", "stock": 98},
            {"store_id": "S03", "store_name": "广州旗舰店", "stock": 75},
            {"store_id": "S04", "store_name": "线上仓库", "stock": 287},
        ],
    },
    "P1002": {
        "product_id": "P1002",
        "product_name": "Samsung Galaxy S24 Ultra",
        "total_stock": 320,
        "available_stock": 205,
        "reserved_stock": 115,
        "stores": [
            {"store_id": "S01", "store_name": "北京旗舰店", "stock": 55},
            {"store_id": "S02", "store_name": "上海旗舰店", "stock": 48},
            {"store_id": "S04", "store_name": "线上仓库", "stock": 217},
        ],
    },
    "P2001": {
        "product_id": "P2001",
        "product_name": "MacBook Pro 14英寸 M3 Pro",
        "total_stock": 150,
        "available_stock": 67,
        "reserved_stock": 83,
        "stores": [
            {"store_id": "S01", "store_name": "北京旗舰店", "stock": 30},
            {"store_id": "S02", "store_name": "上海旗舰店", "stock": 25},
            {"store_id": "S04", "store_name": "线上仓库", "stock": 95},
        ],
    },
    "P4001": {
        "product_id": "P4001",
        "product_name": "戴森 V15 无线吸尘器",
        "total_stock": 200,
        "available_stock": 143,
        "reserved_stock": 57,
        "stores": [
            {"store_id": "S01", "store_name": "北京旗舰店", "stock": 35},
            {"store_id": "S03", "store_name": "广州旗舰店", "stock": 28},
            {"store_id": "S04", "store_name": "线上仓库", "stock": 137},
        ],
    },
    "P5001": {
        "product_id": "P5001",
        "product_name": "索尼 WH-1000XM5 降噪耳机",
        "total_stock": 450,
        "available_stock": 389,
        "reserved_stock": 61,
        "stores": [
            {"store_id": "S01", "store_name": "北京旗舰店", "stock": 80},
            {"store_id": "S02", "store_name": "上海旗舰店", "stock": 65},
            {"store_id": "S03", "store_name": "广州旗舰店", "stock": 50},
            {"store_id": "S04", "store_name": "线上仓库", "stock": 255},
        ],
    },
}


# ---------------------------------------------------------------------------
# 模拟商品数据
# ---------------------------------------------------------------------------

MOCK_PRODUCTS: dict[str, dict] = {
    "P1001": {
        "product_id": "P1001",
        "name": "iPhone 15 Pro Max 256GB",
        "category": "phones",
        "brand": "Apple",
        "price": 9999.0,
        "original_price": 9999.0,
        "specs": {
            "屏幕": "6.7英寸 Super Retina XDR OLED",
            "处理器": "A17 Pro 芯片",
            "存储": "256GB",
            "电池": "4422mAh",
            "摄像头": "4800万主摄 + 1200万超广角 + 1200万长焦",
            "操作系统": "iOS 17",
        },
        "features": ["钛金属边框", "USB-C 接口", "动作按钮", "5倍光学变焦", "ProRes 视频录制"],
        "availability": True,
        "rating": 4.8,
        "review_count": 12580,
    },
    "P1002": {
        "product_id": "P1002",
        "name": "Samsung Galaxy S24 Ultra",
        "category": "phones",
        "brand": "Samsung",
        "price": 9699.0,
        "original_price": 9699.0,
        "specs": {
            "屏幕": "6.8英寸 Dynamic AMOLED 2X",
            "处理器": "骁龙 8 Gen 3 for Galaxy",
            "存储": "256GB",
            "电池": "5000mAh",
            "摄像头": "2亿主摄 + 1200万超广角 + 5000万长焦 + 1000万潜望",
            "操作系统": "Android 14 / One UI 6.1",
        },
        "features": ["S Pen 内置", "Galaxy AI 智能功能", "钛金属边框", "防尘防水 IP68", "卫星通信"],
        "availability": True,
        "rating": 4.7,
        "review_count": 8920,
    },
    "P2001": {
        "product_id": "P2001",
        "name": "MacBook Pro 14英寸 M3 Pro",
        "category": "laptops",
        "brand": "Apple",
        "price": 14999.0,
        "original_price": 14999.0,
        "specs": {
            "屏幕": "14.2英寸 Liquid Retina XDR",
            "处理器": "Apple M3 Pro (11核CPU + 14核GPU)",
            "内存": "18GB 统一内存",
            "存储": "512GB SSD",
            "电池续航": "最长17小时",
            "重量": "1.61kg",
        },
        "features": ["MagSafe 充电", "HDMI 2.1", "SDXC 卡槽", "六扬声器系统", "1080p FaceTime 摄像头"],
        "availability": True,
        "rating": 4.9,
        "review_count": 6340,
    },
    "P4001": {
        "product_id": "P4001",
        "name": "戴森 V15 Detect Absolute 无线吸尘器",
        "category": "appliances",
        "brand": "Dyson",
        "price": 4990.0,
        "original_price": 5490.0,
        "specs": {
            "吸力": "230AW",
            "电池续航": "最长60分钟",
            "尘筒容量": "0.76L",
            "重量": "3.1kg",
            "噪音": "约80dB",
            "充电时间": "4.5小时",
        },
        "features": ["激光探测技术", "压电传感器", "LCD 屏幕实时显示", "整机 HEPA 过滤", "自适应吸力调节"],
        "availability": True,
        "rating": 4.6,
        "review_count": 3210,
    },
    "P5001": {
        "product_id": "P5001",
        "name": "索尼 WH-1000XM5 降噪耳机",
        "category": "appliances",
        "brand": "Sony",
        "price": 2499.0,
        "original_price": 2999.0,
        "specs": {
            "类型": "头戴式无线降噪耳机",
            "驱动单元": "30mm",
            "频响范围": "4Hz-40kHz",
            "降噪": "集成处理器 V1 + QN1",
            "续航": "最长30小时",
            "重量": "250g",
        },
        "features": ["自适应降噪", "多点连接", "快速充电(3分钟=3小时)", "佩戴检测", "LDAC 高品质传输"],
        "availability": True,
        "rating": 4.7,
        "review_count": 9870,
    },
    "P5002": {
        "product_id": "P5002",
        "name": "索尼 WF-1000XM5 真无线耳机",
        "category": "appliances",
        "brand": "Sony",
        "price": 1999.0,
        "original_price": 1999.0,
        "specs": {
            "类型": "真无线降噪耳机",
            "驱动单元": "8.4mm",
            "频响范围": "20Hz-40kHz",
            "降噪": "集成处理器 V2",
            "续航": "耳机8小时 + 充电盒16小时",
            "重量": "5.9g(单只)",
        },
        "features": ["自适应降噪", "LDAC / DSEE Extreme", "IPX4 防水", "骨传导传感器通话", "多点连接"],
        "availability": True,
        "rating": 4.5,
        "review_count": 5430,
    },
    "P3005": {
        "product_id": "P3005",
        "name": "Apple Magic Mouse",
        "category": "appliances",
        "brand": "Apple",
        "price": 599.0,
        "original_price": 699.0,
        "specs": {
            "连接": "蓝牙 / Lightning",
            "电池": "内置锂电池",
            "续航": "约1个月",
            "表面": "Multi-Touch",
            "重量": "99g",
        },
        "features": ["Multi-Touch 手势", "Lightning 充电", "无缝铝合金外壳"],
        "availability": True,
        "rating": 4.2,
        "review_count": 15200,
    },
}

# 按名称索引（辅助查询）
_PRODUCT_NAME_INDEX: dict[str, str] = {
    v["name"]: k for k, v in MOCK_PRODUCTS.items()
}


# ---------------------------------------------------------------------------
# 模拟物流数据
# ---------------------------------------------------------------------------

MOCK_LOGISTICS: dict[str, dict] = {
    "SF1234567890": {
        "tracking_number": "SF1234567890",
        "carrier": "顺丰速运",
        "order_id": "ORD-20240301-001",
        "status": "运输中",
        "origin": "深圳市南山区智慧商城仓储中心",
        "destination": "北京市朝阳区xx小区",
        "timeline": [
            {"time": "2024-03-01 18:00:00", "location": "深圳南山", "event": "快件已揽收"},
            {"time": "2024-03-01 22:30:00", "location": "深圳集散中心", "event": "快件已到达深圳集散中心"},
            {"time": "2024-03-02 05:15:00", "location": "深圳集散中心", "event": "快件已发出，下一站北京"},
            {"time": "2024-03-02 14:20:00", "location": "北京集散中心", "event": "快件已到达北京集散中心"},
            {"time": "2024-03-03 08:00:00", "location": "北京朝阳营业部", "event": "快件派送中，派送员:张师傅 电话:138****0001"},
        ],
    },
    "JD9876543210": {
        "tracking_number": "JD9876543210",
        "carrier": "京东物流",
        "order_id": "ORD-20240228-003",
        "status": "已签收",
        "origin": "广州市黄埔区京东仓储中心",
        "destination": "广州市天河区xx路",
        "timeline": [
            {"time": "2024-02-28 14:00:00", "location": "广州黄埔仓", "event": "商品已出库"},
            {"time": "2024-02-28 16:30:00", "location": "广州黄埔", "event": "快件已揽收"},
            {"time": "2024-02-28 22:00:00", "location": "广州分拨中心", "event": "快件已到达广州分拨中心"},
            {"time": "2024-03-01 06:00:00", "location": "广州天河营业部", "event": "快件派送中"},
            {"time": "2024-03-01 10:25:00", "location": "广州天河区", "event": "已签收，签收人:本人签收"},
        ],
    },
    "ZT2024031012345": {
        "tracking_number": "ZT2024031012345",
        "carrier": "中通快递",
        "order_id": "ORD-20240310-005",
        "status": "运输中",
        "origin": "上海市嘉定区智慧商城仓储中心",
        "destination": "杭州市西湖区xx路",
        "timeline": [
            {"time": "2024-03-10 15:00:00", "location": "上海嘉定", "event": "快件已揽收"},
            {"time": "2024-03-10 20:00:00", "location": "上海转运中心", "event": "快件已到达上海转运中心"},
            {"time": "2024-03-11 04:30:00", "location": "上海转运中心", "event": "快件已发出，下一站杭州"},
            {"time": "2024-03-11 09:00:00", "location": "杭州转运中心", "event": "快件已到达杭州转运中心"},
        ],
    },
}

# 按订单号索引物流（辅助查询）
_ORDER_LOGISTICS_INDEX: dict[str, str] = {
    v["order_id"]: k for k, v in MOCK_LOGISTICS.items()
}


# ---------------------------------------------------------------------------
# 查询函数
# ---------------------------------------------------------------------------

def get_order(order_id: str) -> dict | None:
    """根据订单号查询订单信息。"""
    return MOCK_ORDERS.get(order_id)


def get_order_by_phone(phone: str) -> list[dict]:
    """根据手机号查询订单列表（模糊匹配掩码号码）。"""
    results = []
    for order in MOCK_ORDERS.values():
        if phone in order.get("customer_phone", "") or order.get("customer_phone", "") in phone:
            results.append(order)
    return results


def get_inventory(product_id: str) -> dict | None:
    """根据商品 ID 查询库存信息。"""
    return MOCK_INVENTORY.get(product_id)


def get_inventory_by_name(product_name: str) -> dict | None:
    """根据商品名称模糊查询库存信息。"""
    for inv in MOCK_INVENTORY.values():
        if product_name.lower() in inv["product_name"].lower():
            return inv
    return None


def get_product(product_id: str) -> dict | None:
    """根据商品 ID 查询商品详情。"""
    return MOCK_PRODUCTS.get(product_id)


def get_product_by_name(product_name: str) -> dict | None:
    """根据商品名称模糊查询商品详情。"""
    # 精确匹配
    pid = _PRODUCT_NAME_INDEX.get(product_name)
    if pid:
        return MOCK_PRODUCTS[pid]
    # 模糊匹配
    for product in MOCK_PRODUCTS.values():
        if product_name.lower() in product["name"].lower():
            return product
    return None


def get_logistics(tracking_number: str) -> dict | None:
    """根据物流单号查询物流信息。"""
    return MOCK_LOGISTICS.get(tracking_number)


def get_logistics_by_order(order_id: str) -> dict | None:
    """根据订单号查询物流信息。"""
    tn = _ORDER_LOGISTICS_INDEX.get(order_id)
    if tn:
        return MOCK_LOGISTICS.get(tn)
    return None


def create_refund(order_id: str, reason: str, refund_type: str = "full") -> dict | None:
    """模拟创建退款申请。"""
    order = get_order(order_id)
    if not order:
        return None

    now = datetime.now()
    refund_amount = order["total_amount"]
    if refund_type == "partial":
        refund_amount = round(refund_amount * 0.8, 2)

    return {
        "refund_id": f"RF-{now.strftime('%Y%m%d%H%M%S')}-{order_id[-3:]}",
        "order_id": order_id,
        "status": "审核中",
        "reason": reason,
        "refund_type": "全额退款" if refund_type == "full" else "部分退款",
        "refund_amount": refund_amount,
        "original_amount": order["total_amount"],
        "estimated_days": 3 if refund_type == "full" else 5,
        "created_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "payment_method": order.get("payment_method", "原路退回"),
    }
