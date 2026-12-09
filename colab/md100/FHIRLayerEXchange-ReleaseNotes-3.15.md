<!-- image -->

## FHIR Layer EXchange (FLEX) Release Notes

## Release #: 3.15 Release Date: December 10, 2024

\_\_\_\_\_\_\_\_\_\_

## What's New with this Release

## A. Access Management

1. Admin Portal
- a. No new enhancements for this release.
2. Vendor Portal
- a. No new enhancements for this release.
3. Member Portal
- a. Peoples Health IDP (Identity Provider) has been changed from HealthX to HSID.
4. Authorization/Authentication
- a. The authorization workflow for Peoples Health has changed to accommodate HSID as the IDP instead of HealthX
- b. App vendors to use the following domain now: peoplehealth.authz.flex.optum.com
- c. The relevant OAuth Endpoints have been updated too, and they are as follows:
11. [c.1. Authorize Endpoint: https://peoplehealth.authz.flex.optum.com/oauth/authorize](https://peoplehealth.authz.flex.optum.com/oauth/authorize)
12. [c.2. Token Endpoint: https://peoplehealth.authz.flex.optum.com/oauth/token](https://peoplehealth.authz.flex.optum.com/oauth/)

## B. Framework

1. FLEX Server
- a. No new enhancements for this release.

## C. Patient Access APIs

1. Claims
- a. California commercial members included in the NICE data source can now access their claims and clinical data via the Patient Access API
- b. FLEX has added formatting which will add the '.' is there after the 3rd character when it is missing from a diagnosis code.
2. Clinical
- a. FLEX has added formatting which will add the '.' is there after the 3rd character when it is missing from a diagnosis code.
3. Formulary (Plan/Member)
- a. No new enhancements for this release.

## D. Public Directory APIs

1. Provider Directory
- a. No new enhancements for this release.
2. Formulary Directory
- a. No new enhancements for this release. .

## Defect Fixes in this Release

1. No defect fixes for this release.