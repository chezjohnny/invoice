import { Component, inject, input, output } from '@angular/core';
import { I18nService } from '../../core/i18n/i18n.service';

/**
 * A form's buttons, stuck to the bottom of the screen within thumb reach on a
 * phone: cancel, any projected extra action, then submit. Place it inside the form.
 * On a phone, the extra action takes a full row above cancel and submit, and the bar
 * the full width of the screen (the negative margins undo the editor page's padding).
 */
@Component({
  selector: 'app-form-actions',
  host: {
    class: 'sticky bottom-0 z-10 grid grid-cols-2 sm:flex sm:justify-end gap-2 mt-6 -mx-4 -mb-4 px-4 py-3 md:mx-0 md:mb-0 md:px-0 bg-base-100 border-t border-base-200',
  },
  template: `
    <button type="button" class="btn btn-ghost" (click)="cancelled.emit()">{{ t().common.cancel }}</button>
    <div class="order-first col-span-2 grid empty:hidden sm:contents"><ng-content /></div>
    <button type="submit" class="btn btn-primary" [disabled]="busy()">
      @if (busy()) { <span class="loading loading-spinner loading-xs"></span> }
      {{ submitLabel() ?? t().common.save }}
    </button>
  `,
})
export class FormActionsComponent {
  /** Defaults to "Save". */
  readonly submitLabel = input<string>();
  /** While the submitted data is being saved: the submit button is disabled. */
  readonly busy = input(false);
  readonly cancelled = output<void>();

  protected readonly t = inject(I18nService).T;
}
