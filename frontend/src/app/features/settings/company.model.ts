export interface CompanyProfile {
  companyName: string;
  addressLine1: string;
  addressLine2: string | null;
  postalCode: string;
  city: string;
  country: string;
  iban: string | null;
  twintPhone: string | null;
  phone: string | null;
  vatNumber: string | null;
  defaultVatRate: number | null;
  paymentTermsDays: number;
  /** New deadline a payment reminder gives, counted from its date. */
  reminderTermsDays: number;
  isComplete: boolean;
  /** Printed at the top right of the invoices; uploaded and removed on its own. */
  hasLogo: boolean;
}

export type CompanyProfileData = Omit<CompanyProfile, 'isComplete' | 'hasLogo'>;
