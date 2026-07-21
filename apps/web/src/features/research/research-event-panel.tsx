import Link from "next/link";
import { useState } from "react";
import type { FormEvent } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyActionGroup, EmptyState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { NewsArticleRead } from "@/types/news";

import { eventTypeText, formatDateTime } from "./research-format";
import { ResearchMetric, ResearchSection } from "./research-workspace-frame";

type ResearchEventPanelProps = {
  articles: NewsArticleRead[];
  onSearch?: (query: string) => Promise<void>;
  searching?: boolean;
};

function linkedInstrumentsText(article: NewsArticleRead) {
  return (
    article.instrument_links.map((link) => `${link.market} / ${link.symbol}`).join("、") ||
    "未关联标的"
  );
}

function originalDocumentUrl(article: NewsArticleRead) {
  return article.source_document.document_url ?? article.canonical_url;
}

function archiveStatusText(article: NewsArticleRead) {
  const status = article.source_document.archive_status;
  if (status === "completed") return "原文已归档";
  if (status === "queued" || status === "running") return "原文归档中";
  if (status === "failed") return "原文归档失败";
  return article.source_document.evidence_record_id && originalDocumentUrl(article)
    ? "仅外部原文"
    : null;
}

export function ResearchEventPanel({ articles, onSearch, searching = false }: ResearchEventPanelProps) {
  const [query, setQuery] = useState("");
  const highImportanceCount = articles.filter((article) => article.importance >= 7).length;
  const sourceCount = new Set(articles.map((article) => article.source.code)).size;
  const linkedInstrumentCount = new Set(
    articles.flatMap((article) =>
      article.instrument_links.map((link) => `${link.market}:${link.symbol}`),
    ),
  ).size;

  async function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (onSearch) await onSearch(query.trim());
  }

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
        {onSearch ? (
          <form className="mb-3" onSubmit={handleSearch}>
            <FieldGroup className="flex gap-2 sm:flex-row sm:items-end">
              <Field>
                <FieldLabel className="sr-only" htmlFor="research-event-search">
                  检索公告正文
                </FieldLabel>
                <Input
                  id="research-event-search"
                  minLength={2}
                  name="research_event_search"
                  onChange={(event) => setQuery(event.target.value)}
                  placeholder="检索标题、摘要或已提取 PDF 正文"
                  value={query}
                />
              </Field>
              <Button
                disabled={searching || (query.length > 0 && query.trim().length < 2)}
                type="submit"
              >
                {searching ? "检索中" : "检索证据"}
              </Button>
            </FieldGroup>
          </form>
        ) : null}
        <div className="flex flex-col gap-3">
          {articles.map((article) => (
            <Card className="shadow-none" key={article.id}>
              <CardContent className="p-4">
                <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="secondary">{article.source.code}</Badge>
                      <Badge variant="secondary">{eventTypeText(article.event_type)}</Badge>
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
                    {article.source_document.extraction_excerpt ? (
                      <p className="mt-2 line-clamp-3 text-xs leading-5 text-muted-foreground">
                        提取正文：{article.source_document.extraction_excerpt}
                      </p>
                    ) : null}
                  </div>
                  <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
                    <span>{formatDateTime(article.published_at)}</span>
                    {article.source_document.evidence_record_id ? (
                      <Badge variant="outline">DataHub 证据</Badge>
                    ) : null}
                    {archiveStatusText(article) ? (
                      <Badge
                        variant={
                          article.source_document.archive_status === "completed"
                            ? "secondary"
                            : "outline"
                        }
                      >
                        {archiveStatusText(article)}
                      </Badge>
                    ) : null}
                    {article.source_document.extraction_requires_ocr ? (
                      <Badge variant="outline">正文需 OCR</Badge>
                    ) : article.source_document.extraction_status === "completed" ? (
                      <Badge variant="secondary">正文已提取</Badge>
                    ) : article.source_document.extraction_status === "queued" ||
                      article.source_document.extraction_status === "running" ? (
                      <Badge variant="outline">正文提取中</Badge>
                    ) : article.source_document.extraction_status === "failed" ? (
                      <Badge variant="outline">正文提取失败</Badge>
                    ) : null}
                    {originalDocumentUrl(article) ? (
                      <Button asChild size="sm" variant="outline">
                        <a
                          href={originalDocumentUrl(article) ?? undefined}
                          rel="noreferrer noopener"
                          target="_blank"
                        >
                          查看原文
                        </a>
                      </Button>
                    ) : null}
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
          {articles.length === 0 ? (
            <EmptyState title="暂无事件线索"
              action={
                <EmptyActionGroup label="事件线索恢复路径">
                  <Button asChild size="sm">
                    <Link href="/data/runs">同步事件数据</Link>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/research/instrument-pool">管理标的范围</Link>
                  </Button>
                </EmptyActionGroup>
            }
          >
              暂无事件线索。先同步公告和新闻，再把高重要性事件关联到观察标的，避免研究只看价格不看催化。
            </EmptyState>
          ) : null}
        </div>
      </ResearchSection>

      <ResearchSection
        description="将事件与标的显式关联，明确影响范围和后续研究对象。"
        title="事件影响范围"
      >
        <Table aria-label="事件影响范围" className="min-w-[720px]">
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
                    {article.source_document?.title ?? eventTypeText(article.event_type)}
                  </div>
                </TableCell>
                <TableCell>{linkedInstrumentsText(article)}</TableCell>
                <TableCell>{article.source.name}</TableCell>
                <TableCell>{formatDateTime(article.published_at)}</TableCell>
              </TableRow>
            ))}
            {articles.length === 0 ? (
              <TableRow>
                <TableCell colSpan={4}>
                  <EmptyState title="暂无事件影响范围"
                    action={
                      <EmptyActionGroup label="事件影响范围恢复路径">
                        <Button asChild size="sm">
                          <Link href="/data/runs">同步事件数据</Link>
                        </Button>
                        <Button asChild size="sm" variant="outline">
                          <Link href="/research/instrument-pool">管理标的范围</Link>
                        </Button>
                      </EmptyActionGroup>
                    }
                  >
                    暂无事件影响范围记录。先确认事件是否关联到候选标的，再回到标的管理维护观察池。
                  </EmptyState>
                </TableCell>
              </TableRow>
            ) : null}
          </TableBody>
        </Table>
      </ResearchSection>
    </>
  );
}
