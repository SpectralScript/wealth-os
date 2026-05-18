import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { NewsArticleRead } from "@/types/news";

import { formatDateTime } from "./research-format";
import { ResearchMetric, ResearchSection } from "./research-workspace-frame";

type ResearchEventPanelProps = {
  articles: NewsArticleRead[];
};

function linkedInstrumentsText(article: NewsArticleRead) {
  return (
    article.instrument_links.map((link) => `${link.market} / ${link.symbol}`).join("、") ||
    "未关联标的"
  );
}

export function ResearchEventPanel({ articles }: ResearchEventPanelProps) {
  const highImportanceCount = articles.filter((article) => article.importance >= 7).length;
  const sourceCount = new Set(articles.map((article) => article.source.code)).size;
  const linkedInstrumentCount = new Set(
    articles.flatMap((article) =>
      article.instrument_links.map((link) => `${link.market}:${link.symbol}`),
    ),
  ).size;

  return (
    <>
      <ResearchSection title="指标摘要">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          <ResearchMetric label="事件线索" value={articles.length} />
          <ResearchMetric label="高重要性" value={highImportanceCount} />
          <ResearchMetric label="信息来源" value={sourceCount} />
          <ResearchMetric label="关联标的" value={linkedInstrumentCount} />
        </div>
      </ResearchSection>

      <ResearchSection
        description="集中呈现新闻公告、事件类型和重要性，先判断事件本身，再进入标的或信号分析。"
        title="事件线索"
      >
        <div className="flex flex-col gap-3">
          {articles.map((article) => (
            <Card className="shadow-none" key={article.id}>
              <CardContent className="p-4">
                <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="secondary">{article.source.code}</Badge>
                      <Badge variant="secondary">{article.event_type}</Badge>
                      <Badge variant={article.importance >= 7 ? "destructive" : "outline"}>
                        重要性 {article.importance}
                      </Badge>
                    </div>
                    <h3 className="mt-3 text-base font-semibold text-foreground">{article.title}</h3>
                    {article.summary ? (
                      <p className="mt-2 text-sm leading-6 text-muted-foreground">
                        {article.summary}
                      </p>
                    ) : null}
                  </div>
                  <div className="text-sm text-muted-foreground">
                    {formatDateTime(article.published_at)}
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
          {articles.length === 0 ? (
            <EmptyState>暂无事件线索。</EmptyState>
          ) : null}
        </div>
      </ResearchSection>

      <ResearchSection
        description="将事件与标的显式关联，明确影响范围和后续研究对象。"
        title="事件影响范围"
      >
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>事件</TableHead>
              <TableHead>关联标的</TableHead>
              <TableHead>来源</TableHead>
              <TableHead>时间</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {articles.map((article) => (
              <TableRow key={article.id}>
                <TableCell>
                  <div className="font-medium text-foreground">{article.title}</div>
                  <div className="mt-1 text-xs text-muted-foreground">
                    {article.source_document?.title ?? article.event_type}
                  </div>
                </TableCell>
                <TableCell>{linkedInstrumentsText(article)}</TableCell>
                <TableCell>{article.source.name}</TableCell>
                <TableCell>{formatDateTime(article.published_at)}</TableCell>
              </TableRow>
            ))}
            {articles.length === 0 ? (
              <TableRow>
                <TableCell className="text-muted-foreground" colSpan={4}>
                  暂无事件影响范围记录。
                </TableCell>
              </TableRow>
            ) : null}
          </TableBody>
        </Table>
      </ResearchSection>
    </>
  );
}
