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
  evidence_record_id?: string | null;
  evidence_data_item_code?: string | null;
  evidence_known_at?: string | null;
  evidence_ingested_at?: string | null;
  content_excerpt?: string | null;
  archive_status?: string | null;
  archive_sha256?: string | null;
  archive_media_type?: string | null;
  archive_size_bytes?: number | null;
  archive_fetched_at?: string | null;
  extraction_status?: string | null;
  extraction_excerpt?: string | null;
  extraction_page_count?: number | null;
  extraction_char_count?: number | null;
  extraction_text_sha256?: string | null;
  extraction_requires_ocr?: boolean | null;
  extraction_truncated?: boolean | null;
  extraction_parser?: string | null;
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
