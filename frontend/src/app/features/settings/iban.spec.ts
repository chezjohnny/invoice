import { isQrIban, isValidQrBillIban, normalizeIban } from './iban';

describe('IBAN', () => {
  it('accepts a Swiss IBAN with a valid checksum', () => {
    expect(isValidQrBillIban(normalizeIban('ch93 0076 2011 6238 5295 7'))).toBe(true);
    expect(isValidQrBillIban('CH9400762011623852957')).toBe(false);
    expect(isValidQrBillIban('FR7630006000011234567890189')).toBe(false);
  });

  it('refuses a QR-IBAN, valid as it is: it needs a QR reference', () => {
    const qrIban = normalizeIban('CH44 3199 9123 0008 8901 2');
    expect(isQrIban(qrIban)).toBe(true);
    expect(isValidQrBillIban(qrIban)).toBe(false);
    expect(isQrIban('CH9300762011623852957')).toBe(false);
  });
});
