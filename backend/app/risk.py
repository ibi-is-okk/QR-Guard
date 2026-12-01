def _requested_model_results(ml: dict) -> tuple[list[dict], bool, bool]:
    """Return selected results, whether all were intentionally disabled, and completion."""
    requested = ml.get("requested_models") or {}
    model_results = ml.get("models") or {}
    enabled_names = [name for name, enabled in requested.items() if enabled]
    if not requested:  # Compatibility with a legacy single-model response.
        if ml.get("status") == "available":
            return [{"status": "available", "prediction": ml.get("prediction")}], False, True
        return [], False, False
    selected_results = [model_results.get(name, {"status": "unavailable"}) for name in enabled_names]
    all_disabled = len(enabled_names) == 0
    completed = all(result.get("status") == "available" for result in selected_results)
    return selected_results, all_disabled, completed


def assess_risk(intel: dict, ml: dict, resolution: dict) -> tuple[str, int | None, list[str]]:
    reasons = []

    # Confirmed intelligence matches always outrank ML output and every other signal.
    
    # Active confirmed intelligence matches always outrank ML output.
    if any(result.get("status") == "match" for result in intel.values()):
        for name, result in intel.items():
            if result.get("status") == "match":
                reasons.append(f"Confirmed active threat match from {name.replace('_', ' ').title()}.")
        return "dangerous", 100, reasons

    # Historical or uncertain URLhaus records are retained as warning signals.
    historical_intel = [
        name for name, result in intel.items()
        if result.get("status") in {"historical", "uncertain"}
    ]

    for name in historical_intel:
        result = intel[name]
        reasons.append(
            f"{name.replace('_', ' ').title()}: {result.get('detail', 'Historical or uncertain threat record.')}"
        )

    if resolution.get("status") == "blocked":
        return "suspicious", 75, ["The destination was blocked by URL safety policy and was not fetched or submitted to external threat services."]
    if resolution.get("status") == "limit_exceeded":
        reasons.append("The URL exceeded the redirect limit; the final destination could not be verified.")
        return "suspicious", 70, reasons
    if resolution.get("status") == "unresolved":
        reasons.append("The destination could not be reliably resolved.")
    if len(resolution.get("redirect_chain", [])) > 1:
        reasons.append(f"The URL redirects through {len(resolution['redirect_chain']) - 1} hop(s). Review the final destination carefully.")

    model_results, all_models_disabled, all_selected_completed = _requested_model_results(ml)
    malicious_models = [
        result.get("model") or "selected model"
        for result in model_results
        if result.get("status") == "available" and result.get("prediction") == "malicious"
    ]
    if malicious_models:
        reasons.append("The following selected ML model(s) classified the URL as potentially malicious: " + ", ".join(malicious_models) + ".")
        return "suspicious", 65, reasons

    if all_models_disabled:
        reasons.append("All ML models were disabled by the user; this scan relies on URL safety and threat-intelligence checks only.")
    elif all_selected_completed:
        reasons.append("All selected ML models completed and classified the URL as legitimate; this is not proof of safety.")
    elif ml.get("status") in {"partial", "unavailable"}:
        unavailable = [
            name.replace("_", " ")
            for name, result in (ml.get("models") or {}).items()
            if result.get("status") == "unavailable"
        ]
        reasons.append("Some selected ML models were unavailable: " + (", ".join(unavailable) if unavailable else "model artifacts not installed") + ".")

    unavailable_intel = [name for name, result in intel.items() if result.get("status") == "unavailable"]
    if unavailable_intel:
        reasons.append("Some threat-intelligence checks were unavailable: " + ", ".join(unavailable_intel) + ".")

    completed_intel = {"clean", "historical"}
    all_intel_clean = bool(intel) and all(
        result.get("status") in completed_intel
        for result in intel.values()
    )
    no_redirect_concern = resolution.get("status") == "resolved" and len(resolution.get("redirect_chain", [])) <= 1
    models_complete_or_disabled = all_selected_completed or all_models_disabled

    if all_intel_clean and models_complete_or_disabled and no_redirect_concern:
        reasons.append("All configured threat-intelligence checks completed without a match and the selected ML checks raised no malicious classification. Safe means no threat was detected by the checks performed, not that the URL is guaranteed safe.")
        return "safe", 5, reasons

    if reasons and not no_redirect_concern:
        return "suspicious", 55, reasons
    reasons.append("All configured threat-intelligence checks completed without an active threat match, and the selected ML checks raised no malicious classification. Historical threat records may still be present. Safe means no active threat was detected by the checks performed, not that the URL is guaranteed safe.")
    return "unknown", None, reasons
