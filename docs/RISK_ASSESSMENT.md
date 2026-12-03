# RISK_ASSESSMENT.md: what could go wrong, and what stops it

The bulletin informs public health action, so a wrong number or an overstated
alert can cause harm: missed outbreaks, wasted response, or lost trust. This
table lists the main risks and the control for each. "Test" names the test that
shows the control works.

| # | Risk | Effect | Control | Test |
|---|---|---|---|---|
| 1 | Bad input rows (negative or blank counts, unknown facility) | Wrong totals | Pandera contracts; bad rows set aside in `rejected_rows`, never repaired; a blank is never read as 0 | `test_validate.py` |
| 2 | Input table with the wrong shape | Silent errors downstream | Run stops with an error | `test_validate.py::test_missing_column_stops_run` |
| 3 | Missing or late reports hide cases | False reassurance | Completeness and timeliness per district (Annex 8G); DQ caveat on signals; guard requires the caveat in the text | `test_dq_checks.py`, `test_guard.py` |
| 4 | Duplicate rows double-count cases | False alarm | Duplicates flagged and removed before signals | `test_dq_checks.py` |
| 5 | Threshold applied wrongly at the boundary | Missed or false epidemic | ≥ rule tested at exactly 2 × baseline and one below | `test_signals.py` |
| 6 | Data-entry outlier creates a false epidemic | Wasted response | Outlier flag shown with the signal in the DQ report for review | `test_dq_checks.py` |
| 7 | LLM invents or miscalculates a number | Wrong figures published | LLM never calculates; guard rejects any number not in the facts or signals | `test_guard.py` |
| 8 | LLM overstates an alert as an outbreak | Unnecessary alarm | Guard rejects "outbreak", "epidemic" or "confirmed" for alert-only diseases | `test_guard.py` |
| 9 | LLM unavailable or returns bad JSON | No bulletin | One retry, then the stub drafter; the reason is recorded | `test_llm.py`, `test_guard.py` |
| 10 | Draft published without review | Unchecked bulletin | Human sign-off; `bulletin_final.md` exists only after approval; rejection needs a comment | `test_signoff.py` |
| 11 | Real surveillance or patient data committed | Privacy breach | Synthetic counts only, labelled synthetic; `outputs/` is git-ignored; no API keys used | Review |
| 12 | Thresholds misquoted from the guideline | Wrong alerts | Every rule cites a page of Uganda IDSR 2021; `check_thresholds` checks the config | `test_dq_checks.py::test_thresholds_file_valid` |

## Remaining limitations

- No laboratory data, so the pipeline never declares a confirmed outbreak.
- The trypanosomiasis baseline uses the previous 4 weeks, not the same period in
  earlier years (one season of synthetic data).
- The guard checks numbers and key words, not every possible misleading phrase:
  the human reviewer remains responsible for the final text.
- The live Gemma 3 drafter has not yet been run on the author's computer
  (Ollama requires macOS 14 or newer); tests use a fake model and the stub.
