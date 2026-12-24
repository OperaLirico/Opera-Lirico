import { readFileSync } from 'node:fs';

// A Google ownership proof has an HTML suffix but must contain exactly one public token.
export function isGoogleProof(filename) {
  if (!/^google[a-f0-9]{12,32}\.html$/.test(filename)) return false;
  if (readFileSync(filename, 'utf8').trim() !== 'google-site-verification: ' + filename) {
    throw Error('Invalid Google verification document: ' + filename);
  }
  return true;
}
