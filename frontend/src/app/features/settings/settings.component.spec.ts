import { provideZonelessChangeDetection } from '@angular/core';
import { of } from 'rxjs';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { NotificationService } from '../../core/notifications/notification.service';
import { TENANT_SERVICE } from '../../core/tokens/tenant-service.token';
import { CompanyProfile, CompanyProfileData } from './company.model';
import { SettingsComponent } from './settings.component';

const PROFILE: CompanyProfile = {
  companyName: 'Cave du Lac Sàrl',
  addressLine1: 'Route du Vignoble 12',
  addressLine2: null,
  postalCode: '1400',
  city: 'Yverdon-les-Bains',
  country: 'CH',
  iban: 'CH5604835012345678009',
  twintPhone: null,
  phone: null,
  vatNumber: null,
  defaultVatRate: 0.081,
  paymentTermsDays: 30,
  reminderTermsDays: 10,
  isComplete: true,
  hasLogo: false,
};
const LOGO = 'data:image/png;base64,iVBORw0KGgo=';

describe('SettingsComponent', () => {
  let fixture: ComponentFixture<SettingsComponent>;
  let updates: CompanyProfileData[];
  let logos: Blob[];
  let removed: number;
  const element = () => fixture.nativeElement as HTMLElement;
  const byId = (id: string) => element().querySelector(`#${id}`) as HTMLInputElement;

  beforeEach(async () => {
    updates = [];
    logos = [];
    removed = 0;
    TestBed.configureTestingModule({
      imports: [SettingsComponent],
      providers: [
        provideZonelessChangeDetection(),
        {
          provide: TENANT_SERVICE,
          useValue: {
            getProfile: () => of(PROFILE),
            updateProfile: (data: CompanyProfileData) => {
              updates.push(data);
              return of({ ...PROFILE, ...data });
            },
            getLogo: () => of(LOGO),
            uploadLogo: (image: Blob) => {
              logos.push(image);
              return of({ ...PROFILE, hasLogo: true });
            },
            removeLogo: () => {
              removed++;
              return of({ ...PROFILE, hasLogo: false });
            },
          },
        },
      ],
    });
    fixture = TestBed.createComponent(SettingsComponent);
    await fixture.whenStable();
  });

  async function type(id: string, value: string): Promise<void> {
    byId(id).value = value;
    byId(id).dispatchEvent(new Event('input'));
    await fixture.whenStable();
  }

  async function save(): Promise<void> {
    element().querySelector('form')!.dispatchEvent(new Event('submit'));
    await fixture.whenStable();
  }

  async function pick(file: File): Promise<void> {
    const input = element().querySelector('input[type="file"]') as HTMLInputElement;
    Object.defineProperty(input, 'files', { value: [file], configurable: true });
    input.dispatchEvent(new Event('change'));
    await fixture.whenStable();
  }

  const shownLogo = () => element().querySelector('img')?.getAttribute('src');

  it('sends a logo once picked, shows it, and takes it away', async () => {
    expect(shownLogo()).toBeUndefined();
    await pick(new File(['png'], 'logo.png', { type: 'image/png' }));
    expect(logos.map((l) => l.type)).toEqual(['image/png']);
    expect(shownLogo()).toBe(LOGO);

    const remove = [...element().querySelectorAll('button')].find((b) => b.textContent?.includes('Retirer'))!;
    remove.click();
    await fixture.whenStable();
    expect(removed).toBe(1);
    expect(shownLogo()).toBeUndefined();
  });

  it('keeps the fields being edited when the logo changes', async () => {
    await type('settings-company-name', 'Cave du Port');
    await pick(new File(['png'], 'logo.png', { type: 'image/png' }));
    expect(shownLogo()).toBe(LOGO);
    expect(byId('settings-company-name').value).toBe('Cave du Port');
    await save();
    expect(updates[0].companyName).toBe('Cave du Port');
  });

  it('tells a QR-IBAN from an invalid IBAN', async () => {
    await type('settings-iban', 'CH44 3199 9123 0008 8901 2');
    await save();
    expect(updates).toEqual([]);
    expect(element().querySelector('.text-error')?.textContent).toContain('QR-IBAN');
  });

  it('refuses a logo of another type, or over 2 MB, before sending it', async () => {
    const notify = TestBed.inject(NotificationService);
    await pick(new File(['gif'], 'logo.gif', { type: 'image/gif' }));
    await pick(new File([new Uint8Array(2 * 1024 * 1024 + 1)], 'logo.png', { type: 'image/png' }));
    expect(logos).toEqual([]);
    expect(notify.notifications().map((n) => n.message)).toEqual([
      'Le logo doit être une image PNG, JPEG ou WebP.',
      'Le logo pèse plus de 2 Mo.',
    ]);
  });

  it('shows the profile, the VAT rate as a percent', () => {
    expect(byId('settings-company-name').value).toBe('Cave du Lac Sàrl');
    expect(byId('settings-vat-rate').value).toBe('8.1');
    expect(byId('settings-terms').value).toBe('30');
  });

  it('refuses an invalid IBAN, a missing name and out-of-range terms', async () => {
    await type('settings-company-name', '  ');
    await type('settings-iban', 'CH00 1234');
    await type('settings-terms', '400');
    await save();
    expect(updates).toEqual([]);
    expect(element().querySelectorAll('.text-error').length).toBe(3);
  });

  it('saves the normalized profile', async () => {
    await type('settings-iban', 'ch56 0483 5012 3456 7800 9');
    await type('settings-twint', '079 123 45 67');
    await type('settings-country', ' ch ');
    await type('settings-vat-rate', '');
    await type('settings-reminder-terms', '15');
    await save();
    expect(updates).toEqual([{
      companyName: 'Cave du Lac Sàrl', addressLine1: 'Route du Vignoble 12', addressLine2: null,
      postalCode: '1400', city: 'Yverdon-les-Bains', country: 'CH', iban: 'CH5604835012345678009',
      twintPhone: '+41791234567', phone: null, vatNumber: null, defaultVatRate: null,
      paymentTermsDays: 30, reminderTermsDays: 15,
    }]);
  });
});
