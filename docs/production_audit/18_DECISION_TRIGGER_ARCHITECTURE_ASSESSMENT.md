# Decision trigger architecture assessment

**Source checkpoint:** `43f768ba86255f315b117c96c3c5fe4fe0db2cbb`.

## Current behavior

`BagCounter.finished()` finalizes a tracked bag after it has not been fully visible for `exit_frames` processed frame indices, or when video ends and `flush=True` (`packet_counter/counter.py:122-141`). This virtual exit trigger is embedded in counting lifecycle. `rk_count.py:221-286` handles the result immediately by requesting a serial pulse and publishing CSV/UI events. There is no trigger interface or configured trigger type. `packet_counter/rs232.py:27-29,93-107` maps DCD pin 1 and exposes modem inputs, but production code does not poll it; F-013.

## Required separation

Keep evidence accumulation independent from decision trigger. A minimal boundary is: inspection processor emits unit identity plus evidence snapshots; trigger source emits timestamped trigger events; an association/finalizer binds a trigger to one unit and produces one immutable decision; output adapter accepts that decision and reports queued/sent/failed health separately. Existing virtual exit trigger remains supported. A physical DCD trigger is a selectable source, independent of inspection mode, with only owner-approved combinations enabled.

## Association and failure cases

The physical event needs a defined relationship to the image unit: sensor placement, beam pattern across a batch/bag, event edge/polarity and debounce; ordering with image observations; multiple units; prolonged/repeated/noisy/missing event; stale or insufficient evidence; trigger loss; stoppage; source restart; duplicate event. No evidence supports “one interruption equals one batch.” On trigger loss, whether to inhibit decisions, alarm, or use virtual fallback is an owner safety decision. Delayed replay of a missed reject is not assumed acceptable.

## Assessment

Common trigger interface is technically feasible, but static source does not support DCD event consumption or trigger-to-track association. The current virtual-line trigger can be retained for post-pack if qualification confirms its exit logic. Pre-pack requires a sensor-bound batch lifecycle and evidence-window policy; this is not achieved merely by enabling DCD polling. F-013 and F-014 track the required enhancement. Hardware qualification is required for electrical/event semantics and latency.
