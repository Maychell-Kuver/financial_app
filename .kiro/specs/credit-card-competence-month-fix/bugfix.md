# Bugfix Requirements Document

## Introduction

A credit card expense is listed in the wrong month. Example: an expense purchased on 10/11/2026 on a card with closing_day=3 and due_day=11 appears only in December instead of November. The monthly listing groups installments by due date, and installments have no competence month (the month of the purchase). The due date calculation also always places installment 1 in the month after the reference month and ignores the card closing day.

Impact: users do not see credit card purchases in the month they were made, and invoice due dates do not follow the card closing rules.

Rule used in this document (revised in the second round, see "Second Round" below; the user definition is authoritative):
- The competence month M of a card covers purchases from day closing_day+1 of M through closing_day of M+1. The invoice of M closes on closing_day of M+1.
- Installment 1 competence is the purchase month if the purchase day is greater than closing_day, otherwise the month before the purchase month. Installment N adds N-1 months.
- The invoice closing month is the competence month plus 1. The due month is the closing month if due_day is greater than closing_day, otherwise the month after it. The due day is clamped to the month length. Installment N adds N-1 months to the due date.
- When a credit expense has no purchase_date, the competence is the reference month chosen by the user (ref_month/ref_year) and the due date is the invoice of that competence, using the same closing and due rules.

Second Round (two new defects, reported after tasks 1 to 15 were completed):
- A) The installment preview in the expense dialog is not refreshed when the purchase date or the due date text changes.
- B) The competence rule above (previously "competence = purchase month") is wrong for purchases on a day less than or equal to closing_day. Due dates were already correct and stay the same for purchases with a purchase_date.
- Example (Nubank, closing_day=3, due_day=11): the November invoice has purchases from 04/11 to 03/12, closes on 03/12 and is due on 11/12.

## Bug Analysis

### Current Behavior (Defect)

1.1 WHEN a credit card expense is purchased on 10/11/2026 on a card with closing_day=3 and due_day=11 THEN the system lists it only in December instead of November.

1.2 WHEN the due date of a credit card installment is calculated THEN the system always places installment 1 in the month after the reference month and ignores the card closing_day (the expense form uses a hardcoded closing_day=1 for the card).

1.3 WHEN the monthly expense listing is built THEN the system groups installments by their due_date month because installments have no competence month, so credit purchases appear in the due month instead of the purchase month.

1.4 WHEN the card reference used by the expense form is loaded THEN the system does not carry the real closing_day of the card.

1.5 WHEN credit card expenses with a purchase_date were saved before this fix THEN the system keeps due dates calculated with the old rule and no competence month.

1.6 WHEN the user types a purchase date (for example 10/11/2026) or a due date in the expense dialog after the preview was already computed THEN the system keeps the stale preview (computed with the fallback purchase date 01/11, showing due 11/11) instead of refreshing it, although saving recomputes correctly (should show 11/12/2026).

1.7 WHEN a credit card purchase is made on a day less than or equal to closing_day (for example 02/11/2026, 03/12/2026 or 01/11/2026 with closing_day=3) THEN the system sets the competence to the purchase month, so the purchase is listed in the wrong month (02/11/2026 appears in November, but belongs to the October invoice due 11/11/2026; 03/12/2026 appears in December, but belongs to the November invoice due 11/12/2026).

1.8 WHEN migration 003 already ran on an existing database THEN the system keeps competence values stored with the wrong rule for credit installments with a purchase day less than or equal to closing_day.

### Expected Behavior (Correct)

2.1 WHEN a credit card expense is purchased on 10/11/2026 on a card with closing_day=3 and due_day=11 THEN the system SHALL list it in November (competence) and set its due date to 11/12/2026.

2.2 WHEN the due date of a credit card installment is calculated THEN the system SHALL use the purchase date and the card closing_day and due_day according to the rule above, and SHALL set the competence of installment N according to the revised rule in requirement 2.9 (superseding the original "purchase month plus N-1"). For example, a purchase on 01/11/2026 with closing_day=3 and due_day=11 SHALL have due date 11/11/2026 and competence October (original text said November; changed by explicit user authorization in the second round).

2.3 WHEN the monthly expense listing is built THEN the system SHALL group installments by competence month (reference_month and reference_year) through a new InstallmentRepository.list_by_reference_period, SHALL still show due_date in the due date column, and SHALL still compute the status (Pago, Pendente, Vencido) from due_date.

2.4 WHEN the card reference is loaded for the expense form THEN the system SHALL carry the real closing_day of the card, and CardRepository.list_all SHALL return it.

2.5 WHEN the database is upgraded THEN the system SHALL add reference_month and reference_year columns to installment (migration 002) and backfill them from the month and year of due_date. After that, a data migration (003) SHALL recalculate due_date and competence only for credit card expenses that have a purchase_date, preserving installment ids so existing payments stay linked. Migration 003 SHALL be idempotent, and the system SHALL create a timestamped, logged backup of the database file before applying pending migrations.

2.6 WHEN a credit expense has no purchase_date THEN the system SHALL use the reference month chosen by the user (ref_month/ref_year) as the competence of installment 1 and SHALL calculate the due date as the invoice of that competence (see requirement 2.10). This supersedes the original "first day of the reference month" fallback.

2.8 WHEN the purchase date text or the due date text changes in the expense dialog THEN the system SHALL refresh the installment preview, so that typing 10/11/2026 on a Nubank card (closing_day=3, due_day=11) shows due 11/12/2026.

2.9 WHEN the competence of a credit card installment is calculated THEN the system SHALL set installment 1 to the purchase month if purchase day > closing_day, otherwise to the month before the purchase month, and installment N to that competence plus N-1 months. Cases (closing_day=3, due_day=11): 10/11/2026 gives competence 11/2026 and due 11/12/2026; 02/11/2026 gives 10/2026 and due 11/11/2026; 03/12/2026 gives 11/2026 and due 11/12/2026; 01/11/2026 gives 10/2026 and due 11/11/2026. Due dates for expenses with a purchase_date SHALL stay the same as before this round.

2.10 WHEN a credit expense has no purchase_date THEN the system SHALL set the competence of installment 1 to ref_month/ref_year, the invoice closing month to ref_month plus 1 (on closing_day), and the due date to the closing month if due_day > closing_day, otherwise the month after it (day clamped), with installment N adding N-1 months to both. Example (closing_day=3, due_day=11, ref 11/2026): competence 11/2026, due 11/12/2026.

2.11 WHEN the database is upgraded THEN the system SHALL apply a new data migration (004) that recalculates reference_month, reference_year and due_date for credit installments of expenses with a purchase_date using the rule in 2.9, with the same selection, skip, log and idempotence semantics as migration 003, preserving installment ids and payments. The existing backup before migrations SHALL cover it. Migration 003 and 004 share one recalculation helper, so on a fresh upgrade 003 already writes the new rule and 004 is a no-op.

2.7 WHEN the card-management and expense specs state that the monthly listing is grouped by due_date (Req 8.1) THEN those specs SHALL be updated to state that the listing is grouped by competence month.

### Unchanged Behavior (Regression Prevention)

3.1 WHEN the payment method is pix, boleto, cash or debit THEN the system SHALL CONTINUE TO calculate due dates as before, and the competence month SHALL equal the month of the installment due_date.

3.2 WHEN an expense is not a credit card expense, or is a credit card expense without a purchase_date, THEN data migration 003 SHALL CONTINUE TO leave its stored due dates unchanged (only the competence backfill from migration 002 applies).

3.3 WHEN installments already have payments THEN the system SHALL CONTINUE TO keep them linked to the same installment ids after migration.

3.4 WHEN the due date column and the status (Pago, Pendente, Vencido) are shown in the listing THEN the system SHALL CONTINUE TO derive them from due_date.

3.5 WHEN a due day exceeds the number of days in the due month THEN the system SHALL CONTINUE TO clamp the due day to the last day of that month.

3.6 WHEN migration 003 runs more than once THEN the system SHALL CONTINUE TO produce the same data as after the first run.

3.7 WHEN existing tests of core, db, ui and desktop run THEN the system SHALL CONTINUE TO pass without deleted or weakened assertions. Exception (explicit, user-authorized contract change of the second round): assertions that encode the old competence rule (competence = purchase month for purchases on day <= closing_day, and the old fallback date) are updated to the rule in 2.9 and 2.10; each one is listed in the tasks.

3.8 WHEN a credit card purchase is made on a day greater than closing_day THEN the system SHALL CONTINUE TO set the competence to the purchase month, and for any purchase_date the due dates SHALL CONTINUE TO be the same as before the second round.

3.9 WHEN the amount, installments, current installment, value type, modality or payment method changes in the expense dialog THEN the system SHALL CONTINUE TO refresh the preview, and saving SHALL CONTINUE TO recompute the schedule.

3.10 WHEN migration 004 runs more than once THEN the system SHALL CONTINUE TO produce the same data as after the first run, and expenses that are not credit or have no purchase_date SHALL CONTINUE TO keep their stored data.

## Bug Condition

```pascal
FUNCTION isBugCondition(X)
  INPUT: X of type ExpenseInput (payment_method, purchase_date, ref_month, ref_year, closing_day, due_day, installments)
  OUTPUT: boolean

  RETURN X.payment_method = credit
END FUNCTION
```

```pascal
// Property: Fix Checking - Competence and due date by closing rules
FOR ALL X WHERE isBugCondition(X) DO
  result ← schedule'(X)
  IF X.purchase_date IS NULL THEN
    comp ← (X.ref_year, X.ref_month)
  ELSE
    comp ← month(X.purchase_date) IF day(X.purchase_date) > X.closing_day ELSE month(X.purchase_date) - 1
  END IF
  closing ← comp + 1
  due_base ← closing IF X.due_day > X.closing_day ELSE closing + 1
  FOR n IN 1..X.installments DO
    ASSERT result[n].due_date = clamp_day(due_base + (n-1), X.due_day)
    ASSERT result[n].competence = comp + (n-1)
  END FOR
END FOR
```

```pascal
// Property: Preservation Checking
FOR ALL X WHERE NOT isBugCondition(X) DO
  ASSERT schedule(X).due_dates = schedule'(X).due_dates
  ASSERT schedule'(X).competence = month(schedule'(X).due_date)
END FOR
```
