# Recordings needed for an HCN fit

> Part of [ion-channel-api](../SKILL.md). Read before planning an HCN fit.

### What HCN Recordings Need

The HCN fit uses only the Activation protocol of the recordings: long hyperpolarizing steps from a depolarized holding voltage. A fit fails, at run time rather than at generation, when:

- A repetition has fewer than 2 steps at or above -50 mV, where the channel is closed; they are used to estimate the leak.
- Fewer than 3 steps have a reliable activation time constant: the current must visibly activate during the step, with a time constant shorter than the step. Longer or more hyperpolarized steps are needed.
- The file has no Activation protocol with a stimulus command ("No usable activation traces").

> **Availability:** as of 2026-12-09, production has no HCN1–4 ion channel recordings (`ion_channel__name__ilike=%hcn%` returns 0), although the HCN1–4 ion channel entities exist. An HCN fit needs recordings uploaded first; check before planning one.
