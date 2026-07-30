export type NewsSourceRead = {
  id: string;
  code: string;
  name: string;
  source_type: string;
};

export type SourceDocumentRead = {
  id: string;
  external_id: string;
  title: string;
  published_at: string;
  canonical_url: string | null;
  content_hash: string;
  document_url: string | null;
  content_excerpt?: string | null;
};

export type NewsInstrumentLinkRead = {
  market: string;
  symbol: string;
};

export type NewsArticleRead = {
  id: string;
  title: string;
  summary: string | null;
  published_at: string;
  canonical_url: string | null;
  content_hash: string;
  event_type: string;
  importance: number;
  source: NewsSourceRead;
  source_document: SourceDocumentRead;
  instrument_links: NewsInstrumentLinkRead[];
};
