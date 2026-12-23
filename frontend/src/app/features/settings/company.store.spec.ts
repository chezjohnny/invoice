import { provideZonelessChangeDetection } from '@angular/core';
import { of, throwError } from 'rxjs';
import { TestBed } from '@angular/core/testing';
import { NotificationService } from '../../core/notifications/notification.service';
import { TENANT_SERVICE } from '../../core/tokens/tenant-service.token';
import { CompanyProfile, CompanyProfileData } from './company.model';
import { CompanyStore } from './company.store';

const INCOMPLETE: CompanyProfile = {
  companyName: 'Cave Test',
  addressLine1: '',
  addressLine2: null,
  postalCode: '',
  city: '',
  country: 'CH',
  iban: null,
  twintPhone: null,
  phone: null,
  vatNumber: null,
  defaultVatRate: null,
  paymentTermsDays: 30,
  reminderTermsDays: 10,
  isComplete: false,
  hasLogo: false,
};

const DATA: CompanyProfileData = {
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
};

describe('CompanyStore', () => {
  let store: InstanceType<typeof CompanyStore>;
  let profile: CompanyProfile;
  let failNext: boolean;

  beforeEach(() => {
    profile = structuredClone(INCOMPLETE);
    failNext = false;
    TestBed.configureTestingModule({
      providers: [
        provideZonelessChangeDetection(),
        {
          provide: TENANT_SERVICE,
          useValue: {
            getProfile: () => (failNext ? throwError(() => new Error('boom')) : of(profile)),
            updateProfile: (data: CompanyProfileData) => {
              if (failNext) return throwError(() => new Error('boom'));
              profile = {
                ...profile,
                ...data,
                isComplete: Boolean(
                  data.companyName && data.addressLine1 && data.postalCode && data.city && data.iban
                ),
              };
              return of(profile);
            },
            uploadLogo: () => (failNext ? throwError(() => new Error('boom')) : of({ ...profile, hasLogo: true })),
            removeLogo: () => of({ ...profile, hasLogo: false }),
          },
        },
      ],
    });
    store = TestBed.inject(CompanyStore);
  });

  it('starts empty and reports no completeness before loading', () => {
    expect(store.profile()).toBeNull();
    expect(store.isIncomplete()).toBe(false);
  });

  it('flags an incomplete profile after load', () => {
    store.load();
    expect(store.profile()?.companyName).toBe('Cave Test');
    expect(store.isIncomplete()).toBe(true);
    expect(store.loading()).toBe(false);
  });

  it('clears the incomplete flag once the profile is saved', () => {
    store.load();
    store.save(DATA);
    expect(store.profile()?.iban).toBe('CH5604835012345678009');
    expect(store.isIncomplete()).toBe(false);
    expect(store.saving()).toBe(false);
  });

  it('notifies on a successful save', () => {
    const notify = TestBed.inject(NotificationService);
    store.load();
    store.save(DATA);
    expect(notify.notifications().some((n) => n.kind === 'success')).toBe(true);
  });

  it('sends and removes the logo apart from the profile, with a message each time', () => {
    const notify = TestBed.inject(NotificationService);
    store.load();
    store.uploadLogo(new Blob(['png'], { type: 'image/png' }));
    expect(store.profile()?.hasLogo).toBe(true);
    expect(store.logoSaving()).toBe(false);
    store.removeLogo();
    expect(store.profile()?.hasLogo).toBe(false);
    expect(notify.notifications().map((n) => n.message)).toEqual(['Logo enregistré.', 'Logo retiré.']);

    failNext = true;
    store.uploadLogo(new Blob(['png'], { type: 'image/png' }));
    expect(store.logoSaving()).toBe(false);
  });

  it('drops the profile on reset so the next tenant starts clean', () => {
    store.load();
    expect(store.profile()).not.toBeNull();

    store.reset();
    expect(store.profile()).toBeNull();
    expect(store.isIncomplete()).toBe(false);
  });

  it('resets the loading flags when the backend fails', () => {
    failNext = true;
    store.load();
    expect(store.profile()).toBeNull();
    expect(store.loading()).toBe(false);

    store.save(DATA);
    expect(store.saving()).toBe(false);
  });
});
