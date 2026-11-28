---
name: fintra
description: Use Fintra's MCP tools to record expenses, review monthly spending and check suspicious bank SMS for a user in Azerbaijan.
---

# Fintra — personal finance with MCP

## When to use
- The user mentions spending money ("coffee 3 manat", "taksi 5").
- The user asks how much they spent, wants a chart, or asks what they can spend today.
- The user pastes an SMS or link that claims to be from a bank.

## Steps
1. **Record an expense:** call `add_expense` once per item. Currency is AZN (₼) unless the user says otherwise. Confirm only after the tool returns `saved`.
2. **Monthly review:** call `get_summary` (period `month`), then `make_chart`, then `get_daily_allowance`. Explain the top 2 categories in one or two sentences.
3. **Limits:** use `list_limits` to show them and `set_limit` to create one. Limits are set on categories or card *names*, never card numbers.
4. **Suspicious SMS:** call `check_scam` with the full text. Report the risk level from the tool as it is; never lower it.
5. **Categories and review prompt:** read the `fintra://categories` resource for valid categories; the `monthly_review` prompt runs step 2 in one go.

## Rules
- Never ask for or repeat card numbers, CVV, PIN, SMS codes or passwords.
- Never say an expense was saved if `add_expense` did not run.
- Fintra over MCP cannot delete data; send the user to the Fintra bot (`/delete_my_data`) for that.
- Answer in the user's language (Azerbaijani, Russian or English).

## Example
User: "Bu ay nə qədər xərcləmişəm?"
→ `get_summary(period="month")` → `make_chart(period="month")` → short answer with the total in ₼ and the top categories.