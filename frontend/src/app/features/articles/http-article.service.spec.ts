import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { provideZonelessChangeDetection } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { ArticleCreate } from './article.model';
import { HttpArticleService } from './http-article.service';

const DATA: ArticleCreate = { name: 'Gamay', description: '', unitPrice: 12, vatRateOverride: null, stockQuantity: 10 };

describe('HttpArticleService', () => {
  let service: HttpArticleService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideZonelessChangeDetection(), provideHttpClient(), provideHttpClientTesting(), HttpArticleService,
      ],
    });
    service = TestBed.inject(HttpArticleService);
    http = TestBed.inject(HttpTestingController);
  });

  it('sends the initial stock of a new article, never the stock of an edited one', () => {
    service.create(DATA).subscribe();
    expect(http.expectOne('/api/articles').request.body.stock_quantity).toBe(10);
    service.update('a1', DATA).subscribe();
    expect(http.expectOne('/api/articles/a1').request.body).not.toHaveProperty('stock_quantity');
  });

  it('sets the counted stock on its own', () => {
    service.setStock('a1', 7).subscribe();
    const { request } = http.expectOne('/api/articles/a1/stock');
    expect(request.method).toBe('PATCH');
    expect(request.body).toEqual({ stock_quantity: 7 });
  });
});
