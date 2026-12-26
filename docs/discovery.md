
# Dellivery NDR Rescue – Discovery Document

## 1. Business Problem

Dellivery handles deliveries for approximately 2,000 D2C brands. Around 18% of COD shipments fail on the first delivery attempt due to customers being unreachable, incorrect addresses, customer refusal, or customers not having cash ready.

The NDR operations team currently contacts customers manually using spreadsheets. The team reaches approximately 35% of customers, sometimes after the courier has already marked the shipment for return.

Each Return to Origin (RTO) costs the brand approximately ₹150–₹200. The objective is to reduce avoidable returns by contacting customers quickly and resolving delivery issues through automated conversations.

## 2. Users and Their Needs

**Customers**
- Understand why delivery failed.
- Reschedule delivery at a convenient time.
- Correct an incorrect or incomplete address.
- Switch from Cash on Delivery (COD) to prepaid payment.
- Communicate in their preferred language.

**NDR Operations Team**
- View customer conversations and shipment recovery status.
- Monitor unresolved and uncertain operations.
- Take over conversations when necessary.
- Track recovery actions and outcomes.

**Operations Managers**
- Monitor RTO reduction and reattempt success.
- Track team performance and recovery costs.
- Identify common delivery failure reasons.

## 3. Proposed Solution and Workflow

1. Receive NDR events from the Transport Management System (TMS).
2. Identify the shipment and delivery failure reason.
3. Initiate a customer conversation through a WhatsApp-style chat interface.
4. Communicate in English, Hindi, Hinglish or Tamil.
5. Understand the customer's response and identify the required action.
6. Collect information for rescheduling, address correction or prepaid conversion.
7. Validate customer-provided information before making TMS changes.
8. Submit confirmed actions to the TMS using idempotency protection.
9. Confirm successful actions only after receiving confirmation.
10. Mark ambiguous write results for reconciliation and human support.
11. Display conversation history and shipment outcomes in the operations dashboard.

## 4. Success Metrics

The four-week pilot targets are:

- Reduce RTO rate from the stated 31% baseline to below 24%, subject to baseline validation against client data.
- Achieve more than 70% successful delivery reattempts.
- Keep median resolution time below two hours.

Additional metrics:
- Number of customers contacted.
- Number of conversations resolved.
- Number and percentage of rescued shipments.
- Address updates confirmed by TMS.
- Reattempts confirmed by TMS.
- Prepaid payment links successfully generated.
- RTO requests confirmed by TMS.
- Uncertain writebacks requiring reconciliation.
- Cost per rescued shipment.

The 18% first-attempt COD failure rate and the 31% RTO baseline represent different measures and should not be treated as interchangeable.

## 5. Project Scope

**In Scope**
- TMS integration through API and polling.
- Automated customer conversations.
- English, Hindi, Hinglish and Tamil support.
- Delivery rescheduling.
- Address correction with pincode serviceability validation.
- COD-to-prepaid conversion and payment-link requests.
- RTO confirmation.
- Customer opt-out through STOP.
- Operations dashboard and conversation history.
- Human takeover and escalation workflows.
- Operational metrics and reporting.

**Out of Scope**
- Refunds, discounts or free delivery promises.
- Unapproved changes to delivery schedules.
- Messaging customers after they opt out.
- Making unsupported promises about delivery outcomes.
- Treating payment-link generation as completed payment.

## 6. Risks and Safeguards

| Risk | Safeguard |
|---|---|
| TMS API failures | Retry safe GET requests with exponential backoff |
| Ambiguous write failures | Mark uncertain, prevent duplicate writes and reconcile with TMS |
| Duplicate operations | Use idempotency keys |
| Invalid delivery address | Validate pincode serviceability |
| Customer data exposure | Mask PII in AI prompts and logs |
| Customer opt-out | Stop further automated messages immediately |
| Incorrect AI decisions | Escalate unresolved cases to human support |
| Unsupported promises | Restrict agent responses |
| Customer abuse | Politely end the conversation |

## 7. Operational Constraints

- Contact customers within 30 minutes of an NDR event.
- Allow reattempt scheduling from today through three days ahead, excluding Sundays.
- Support morning, afternoon and evening delivery slots.
- Respect the TMS limit of 30 requests per minute per API key.
- Retry safe GET requests after temporary failures.
- Do not automatically retry ambiguous POST write failures.
- Use idempotency keys for write operations.
- Send only one reminder when a customer does not respond.
- Transfer unresolved or uncertain conversations to operations support.

## 8. Conclusion

Dellivery NDR Rescue automates failed-delivery recovery through multilingual customer conversations, reliable TMS integration and an operations dashboard.

The solution aims to reduce avoidable RTOs, improve successful delivery reattempts, reduce manual calling effort and provide better visibility into delivery recovery operations.
