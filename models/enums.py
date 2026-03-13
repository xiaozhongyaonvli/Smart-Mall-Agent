"""业务枚举定义。"""

from enum import Enum


class IntentType(str, Enum):
    """用户意图类型。"""

    PRODUCT_CONSULT = "product_consult"
    ORDER_QUERY = "order_query"
    COMPLAINT = "complaint"
    COMPARISON = "comparison"
    RECOMMENDATION = "recommendation"
    CHITCHAT = "chitchat"
    OTHER = "other"


class ProductCategory(str, Enum):
    """商品类目。"""

    PHONES = "phones"
    LAPTOPS = "laptops"
    APPLIANCES = "appliances"


class EntityType(str, Enum):
    """超图实体类型（9 种）。"""

    PRODUCT = "product"
    BRAND = "brand"
    SPEC = "spec"
    FEATURE = "feature"
    PRICE_RANGE = "price_range"
    COMPONENT = "component"
    USE_CASE = "use_case"
    WARRANTY = "warranty"
    PROMOTION = "promotion"


class EdgeType(str, Enum):
    """超边关系类型（10 种）。"""

    HAS_SPEC = "has_spec"
    COMPETES_WITH = "competes_with"
    COMPATIBLE_WITH = "compatible_with"
    PRICED_AT = "priced_at"
    BELONGS_TO = "belongs_to"
    SUITS_FOR = "suits_for"
    REVIEWED_AS = "reviewed_as"
    BUNDLED_WITH = "bundled_with"
    COMPARED_ON = "compared_on"
    PROMOTED_IN = "promoted_in"


class RetrievalPath(str, Enum):
    """检索路径策略。"""

    STRUCTURED = "structured"
    SEMANTIC = "semantic"
    HYBRID = "hybrid"


class ContentType(str, Enum):
    """知识内容类型。"""

    PRODUCT_INFO = "product_info"
    USER_REVIEW = "user_review"
    FAQ = "faq"


class ConversationRole(str, Enum):
    """对话角色。"""

    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class EscalationReason(str, Enum):
    """转人工原因。"""

    ANGRY_CUSTOMER = "angry_customer"
    COMPLEX_ISSUE = "complex_issue"
    EXPLICIT_REQUEST = "explicit_request"
    REPEATED_FAILURE = "repeated_failure"
