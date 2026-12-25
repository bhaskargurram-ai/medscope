# How much worse is a missed finding than a false alarm?

For the clinicians on the study. Five minutes. Please answer from your own practice, before looking at any model result.

A computer tool reads an image and answers whether a finding is there. It can be wrong in two ways, or it can pass the
case on to a person.

For each finding you know well:

1. **Missed finding.** How many false alarms would you accept to avoid one missed finding? (For example 1, 5, 10, 50.)
2. **Passing the case on.** If one false alarm costs 1, what does it cost when the tool says "please ask a person" for a
   case it could have read? (For example 0.1, 0.25, 0.5, 1.)

| Finding | False alarms you would accept to avoid one miss | Cost of passing a case on |
| --- | --- | --- |
| Polyp at colonoscopy | | |
| Breast mass on ultrasound | | |
| Brain tumour on MRI | | |
| Finding on a chest X-ray (nodule, mass, effusion, pneumothorax) | | |
| Liver tumour on MRI | | |

Leave a row empty if it is outside your field.

## For the study team

The short web version with four questions is `reader/weights/index.html`; its answers arrive in the reader study's sheet as
items `wsmall`, `wlarge`, `wtumor` and `wrefer`, pack `weights1`, with the choice in the comment column.

Save the answers as `MyDrive/medscope/review22/clinician_weights.json` before the readings are run, with codes and not names:

    [{"reader": "C1", "finding": "polyp", "miss": 10, "referral": 0.25},
     {"reader": "C2", "finding": "brain tumour", "miss": 20, "referral": 0.1}]
