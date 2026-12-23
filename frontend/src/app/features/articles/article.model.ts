export interface Article {
  id: string;
  name: string;
  description: string;
  unitPrice: number;
  vatRateOverride: number | null;
  stockQuantity: number;
  isArchived: boolean;
}

export interface ArticleListItem extends Article {
  /** Sold on issued and paid invoices, over the sales period (a year or a quarter) or all time. */
  soldQuantity: number;
  /** Left the stock unbilled (tasting, gift, loss…), over the same period. */
  withdrawnQuantity: number;
}

/** What the form edits. Not the stock: an invoice may take some meanwhile. */
export type ArticleData = Omit<Article, 'id' | 'isArchived' | 'stockQuantity'>;

/** A new article comes with its initial stock. */
export type ArticleCreate = ArticleData & Pick<Article, 'stockQuantity'>;
