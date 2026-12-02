"""受管观察与文件入口。配置与授权沿用统一数据源控制面。"""

from dataclasses import dataclass
from types import MappingProxyType

FUTU_CONNECTOR = "futu_openapi"


@dataclass(frozen=True, slots=True)
class ManagedSourceDefinition:
    name: str
    documentation_url: str
    imported: bool = False
    credential_fields: tuple[str, ...] = ()


MANAGED_SOURCE_CONNECTORS = MappingProxyType(
    {
        FUTU_CONNECTOR: ManagedSourceDefinition(
            "富途开放平台",
            "https://open.futunn.com/zh-cn/api/overview/",
            credential_fields=("app_key", "private_key"),
        ),
        "sina_finance": ManagedSourceDefinition("新浪财经", "https://finance.sina.com.cn/"),
        "ecb": ManagedSourceDefinition("欧洲央行", "https://data.ecb.europa.eu/"),
        "eia": ManagedSourceDefinition(
            "美国能源信息署", "https://www.eia.gov/dnav/pet/pet_pri_spt_s1_d.htm"
        ),
        "us_treasury": ManagedSourceDefinition(
            "美国财政部",
            "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView",
        ),
        "china_bond": ManagedSourceDefinition(
            "中债收益率", "https://yield.chinabond.com.cn/cbweb-mn/pgxh/showHistory"
        ),
        "japan_mof": ManagedSourceDefinition(
            "日本财务省",
            "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/index.htm",
        ),
        "ny_fed": ManagedSourceDefinition(
            "纽约联储", "https://www.newyorkfed.org/markets/reference-rates"
        ),
        "federal_reserve": ManagedSourceDefinition(
            "美联储", "https://www.federalreserve.gov/releases/h41/"
        ),
        "wind_indices": ManagedSourceDefinition("万得指数官网", "https://www.windindices.com/"),
        "sse_public": ManagedSourceDefinition(
            "上海证券交易所公开数据", "https://www.sse.com.cn/assortment/stock/list/share/"
        ),
        "news_file_import": ManagedSourceDefinition("资讯文件导入", "", imported=True),
        "broker_statement_file": ManagedSourceDefinition("券商报表文件导入", "", imported=True),
        "research_file_import": ManagedSourceDefinition("研究证据文件导入", "", imported=True),
        "policy_public_disclosure": ManagedSourceDefinition(
            "政策资金公开披露",
            "https://www.sse.com.cn/disclosure/fund/announcement/",
            imported=True,
        ),
        "csrc_public": ManagedSourceDefinition(
            "中国证监会公开要闻", "https://www.csrc.gov.cn/csrc/c100028/common_xq_list.shtml"
        ),
    }
)
