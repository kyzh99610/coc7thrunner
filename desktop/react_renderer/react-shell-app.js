(function () {
  const React = window.React;
  const ReactDOM = window.ReactDOM;

  if (!React || !ReactDOM) {
    document.body.textContent = "当前未加载 React runtime。";
    return;
  }

  const h = React.createElement;

  function readBootstrapConfig() {
    const element = document.getElementById("experimental-react-shell-bootstrap");
    if (!element) {
      return {};
    }
    try {
      return JSON.parse(element.textContent || "{}");
    } catch (_error) {
      return {};
    }
  }

  function toFormBody(payload) {
    const params = new URLSearchParams();
    Object.entries(payload || {}).forEach(([key, value]) => {
      if (value === undefined || value === null || value === "") {
        return;
      }
      params.append(key, String(value));
    });
    return params;
  }

  async function fetchJson(url) {
    const response = await fetch(url, {
      credentials: "same-origin",
      headers: {
        Accept: "application/json",
      },
    });
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.detail || "当前无法加载 React shell state。");
    }
    return payload;
  }

  async function postForm(url, payload) {
    const response = await fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
      },
      body: toFormBody(payload),
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.detail || "当前 React shell action 失败。");
    }
    return data;
  }

  function updateGlobalReadyState(shellState, loading, errorText) {
    const hasState = Boolean(shellState);
    const hasSessionLoop = Boolean(shellState && shellState.session_loop);
    const hasToken = Boolean(shellState && shellState.token_surface);
    const hasObserver = Boolean(shellState && shellState.observer_summary);
    const runtime = (shellState && shellState.runtime) || {};
    window.__cocReactShellReady = hasState && !loading && !errorText;
    window.__cocReactShellSnapshot = {
      sessionId: hasState ? shellState.session.session_id : "",
      hasToken,
      hasObserver,
      hasSessionLoop,
      serviceReady: Boolean(runtime.service_ready),
      runtimeEnabled: Boolean(runtime.enabled),
      livePlaythroughAllowed: Boolean(runtime.live_playthrough_allowed),
      runtimeGateStatus: runtime.gate_status || "",
      ollamaReady: Boolean(
        runtime.provider_kind === "ollama" &&
          runtime.endpoint_reachable &&
          runtime.model_available,
      ),
      notice: hasState ? shellState.notice : "",
      error: errorText || "",
    };
  }

  function toneClass(baseClassName, tone) {
    return tone ? `${baseClassName} ${baseClassName}--${tone}` : baseClassName;
  }

  function Tag(props) {
    return h(
      "span",
      {
        className: toneClass("react-shell-tag", props.tone || ""),
      },
      props.label || "",
    );
  }

  function MetaList(props) {
    const items = (props.items || []).filter(Boolean);
    if (!items.length) {
      return h("p", { className: "react-shell-empty" }, props.emptyText || "当前没有可显示内容。");
    }
    return h(
      "ul",
      { className: "react-shell-meta-list" },
      items.map((item, index) =>
        h("li", { key: `${props.listKey || "item"}-${index}` }, item),
      ),
    );
  }

  function Panel(props) {
    return h(
      "section",
      { className: "react-shell-panel" },
      h(
        "div",
        { className: "react-shell-panel-head" },
        h(
          "div",
          null,
          h("p", { className: "react-shell-eyebrow" }, props.eyebrow || ""),
          h("h2", null, props.title),
          props.summary
            ? h("p", { className: "react-shell-summary" }, props.summary)
            : null,
        ),
        props.tagLabel ? h(Tag, { label: props.tagLabel, tone: props.tagTone }) : null,
      ),
      props.children,
    );
  }

  function StripCluster(props) {
    const strips = ((props.observerSubheader || {}).strips || []).filter(Boolean);
    if (!strips.length) {
      return null;
    }
    return h(
      Panel,
      {
        eyebrow: "React Takeover",
        title: "Observer Subheader",
        summary: "React renderer 直接接住 recall + checkpoint recap 两条高频 strip，保持 wording 与后端 helper 同源。",
        tagLabel: "shared shell",
      },
      h(
        "div",
        { className: "react-shell-strip-cluster" },
        strips.map((strip) =>
          h(
            "div",
            {
              key: strip.element_id,
              id: strip.element_id,
              className: "react-shell-strip",
            },
            h(Tag, { label: strip.tag_label, tone: strip.tag_tone }),
            h(
              "div",
              { className: "react-shell-strip-items" },
              (strip.item_texts || []).map((itemText, index) =>
                h(
                  "span",
                  {
                    key: `${strip.element_id}-item-${index}`,
                    className: "react-shell-strip-item",
                  },
                  itemText,
                ),
              ),
              h(
                "span",
                { className: "react-shell-strip-boundary" },
                strip.boundary_text || "",
              ),
            ),
          ),
        ),
      ),
    );
  }

  function buildRuntimeBridgeState(runtime) {
    const currentRuntimeRoleLabel =
      runtime.gate_status === "service_missing"
        ? "桥接缺失"
        : runtime.gate_status === "disabled"
          ? "未启用"
          : runtime.provider_kind === "ollama"
            ? "正式主线"
            : runtime.provider_kind === "llamacpp"
              ? "future seam"
              : runtime.provider_kind === "openai_compatible"
                ? "通用本地后端"
                : runtime.enabled
                  ? "角色待定"
                  : "未启用";
    const currentRuntimeRoleTone =
      runtime.gate_status === "service_missing" || runtime.gate_status === "disabled"
        ? "warn"
        : runtime.provider_kind === "ollama"
          ? "success"
          : runtime.provider_kind === "llamacpp" ||
              runtime.provider_kind === "openai_compatible" ||
              !runtime.enabled
            ? "warn"
            : "";
    const currentRuntimeGateLabel =
      runtime.gate_status === "service_missing"
        ? "桥接缺失"
        : runtime.gate_status === "disabled"
          ? "准入未启用"
          : runtime.live_playthrough_allowed
            ? "主线已开放"
            : runtime.provider_kind === "llamacpp"
              ? "future seam 阻止"
              : runtime.provider_kind === "openai_compatible"
                ? "通用后端阻止"
                : "主线未开放";
    const currentRuntimeGateTone =
      runtime.gate_status === "service_missing"
        ? "danger"
        : runtime.live_playthrough_allowed
          ? "success"
          : "warn";
    return {
      currentRuntimeRoleLabel,
      currentRuntimeRoleTone,
      currentRuntimeGateLabel,
      currentRuntimeGateTone,
    };
  }

  function buildDashboardSessionState(shellState) {
    const runtime = shellState.runtime || {};
    const session = shellState.session || {};
    const tokenSurface = shellState.token_surface || {};
    const observerSummary = shellState.observer_summary || {};
    const observerSubheader = shellState.observer_subheader || {};
    const sessionLoop = shellState.session_loop || null;
    const scenarioEnding = observerSummary.scenario_preset_ending || null;
    const currentScenarioId = session.scenario_id || "";
    const currentLiveBetaScenarioTemplate =
      currentScenarioId === "scenario.midnight_archive"
        ? "midnight_archive"
        : "whispering_guesthouse";
    const alternateLiveBetaScenarioTemplate =
      currentLiveBetaScenarioTemplate === "midnight_archive"
        ? "whispering_guesthouse"
        : "midnight_archive";
    const currentLiveBetaLabel =
      currentLiveBetaScenarioTemplate === "midnight_archive"
        ? "雨夜档案馆"
        : "雾港旅店";
    const alternateLiveBetaLabel =
      alternateLiveBetaScenarioTemplate === "midnight_archive"
        ? "雨夜档案馆"
        : "雾港旅店";
    const currentPresetBadgeText = session.scenario_title || currentLiveBetaLabel;
    const currentPresetSlug = currentLiveBetaScenarioTemplate;
    const currentEndingJudgmentLabel = scenarioEnding
      ? scenarioEnding.judgment_label || "收尾待判定"
      : tokenSurface.phase === "running"
        ? "进行中"
        : tokenSurface.phase === "done"
          ? "收尾待判定"
          : "尚未开始";
    const currentEndingJudgmentTone =
      currentEndingJudgmentLabel === "明确成功"
        ? "success"
        : currentEndingJudgmentLabel === "崩坏 / 失败" ||
            currentEndingJudgmentLabel === "中止"
          ? "danger"
          : currentEndingJudgmentLabel === "部分成功" ||
              currentEndingJudgmentLabel === "停滞 / 未决" ||
              currentEndingJudgmentLabel === "进行中"
            ? "warn"
            : "";
    const currentRequestPhaseLabel =
      tokenSurface.phase === "running"
        ? "运行中"
        : tokenSurface.phase === "done"
          ? scenarioEnding
            ? "已完成"
            : "收尾待判定"
          : "尚未开始";
    const currentRequestPhaseTone =
      currentRequestPhaseLabel === "已完成"
        ? "success"
        : currentRequestPhaseLabel === "运行中" ||
            currentRequestPhaseLabel === "收尾待判定"
          ? "warn"
          : "";
    const currentSessionLoopLabel = sessionLoop
      ? sessionLoop.can_continue
        ? "可继续"
        : sessionLoop.phase === "terminal"
          ? "已收尾"
          : "继续待定"
      : tokenSurface.phase === "running" || tokenSurface.phase === "done"
        ? "继续待定"
        : "尚未开始";
    const currentSessionLoopTone = sessionLoop
      ? sessionLoop.badge_tone || ""
      : currentSessionLoopLabel === "继续待定"
        ? "warn"
        : "";
    return {
      runtime,
      session,
      tokenSurface,
      observerSummary,
      observerSubheader,
      sessionLoop,
      currentLiveBetaScenarioTemplate,
      alternateLiveBetaScenarioTemplate,
      currentLiveBetaLabel,
      alternateLiveBetaLabel,
      currentPresetBadgeText,
      currentPresetSlug,
      currentEndingJudgmentLabel,
      currentEndingJudgmentTone,
      currentRequestPhaseLabel,
      currentRequestPhaseTone,
      currentSessionLoopLabel,
      currentSessionLoopTone,
      livePlaythroughAllowed: Boolean(runtime.live_playthrough_allowed),
      recapStrips: (observerSubheader.strips || []).filter(Boolean),
      hasRunResult: Boolean(observerSummary.has_run_result),
    };
  }

  function buildDashboardPrimaryActionState(props) {
    if (props.pendingAction === "bootstrap") {
      return {
        chipLabel: "重开中",
        chipTone: "warn",
        title: "正在 fresh 重开当前 demo",
        detail: "React shell 正在重新创建 fresh demo session；等第一屏刷新后再判断下一步。",
        executeMode: "none",
        executeKey: "",
        executeBootstrap: null,
        executeLabel: "",
      };
    }
    if (props.pendingAction === "continue") {
      return {
        chipLabel: "continue",
        chipTone: "warn",
        title: "正在继续下一段 bounded batch",
        detail: "当前 session loop continuation 已提交；等待 checkpoint 与 observer summary 回填。",
        executeMode: "none",
        executeKey: "",
        executeBootstrap: null,
        executeLabel: "",
      };
    }
    if (props.pendingAction === "live-playthrough") {
      return {
        chipLabel: "supervised shell",
        chipTone: "success",
        title: "正在运行 supervised review shell",
        detail: "当前仍是 internal experimental shell；等待本轮结果、checkpoint 与 ending judgment 收束，AI 草稿仍需人工审核。",
        executeMode: "none",
        executeKey: "",
        executeBootstrap: null,
        executeLabel: "",
      };
    }
    if (props.pendingAction === "one-shot") {
      return {
        chipLabel: "one-shot",
        chipTone: "warn",
        title: "正在运行 bounded supervised smoke",
        detail: "当前正在执行一段 bounded supervised smoke；等 observer / recap 刷新后再决定是否继续。",
        executeMode: "none",
        executeKey: "",
        executeBootstrap: null,
        executeLabel: "",
      };
    }
    if (props.tokenSurface.phase === "running") {
      return {
        chipLabel: "运行中",
        chipTone: "warn",
        title: "先等待当前请求收束",
        detail: "当前请求仍在进行中；等这一轮收束后，再决定继续、重开还是切 preset。",
        executeMode: "none",
        executeKey: "",
        executeBootstrap: null,
        executeLabel: "",
      };
    }
    if (props.canContinue) {
      return {
        chipLabel: "continue",
        chipTone: "warn",
        title: "继续下一段 bounded batch",
        detail: "当前 session loop checkpoint 已就绪；最直接的下一步是从下一段继续，不必重新判断 preset 或 runtime。",
        executeMode: "action",
        executeKey: "continue",
        executeBootstrap: null,
        executeLabel: "继续下一段 bounded batch",
      };
    }
    if (props.livePlaythroughAllowed && props.hasRunResult) {
      return {
        chipLabel: "fresh restart",
        chipTone:
          props.currentLiveBetaScenarioTemplate === "midnight_archive"
            ? "warn"
            : "success",
        title: `重新 fresh 启动${props.currentLiveBetaLabel} supervised shell`,
        detail: `当前 ${props.currentLiveBetaLabel} 已有完整结果且 session loop ${props.currentSessionLoopLabel}；如要继续本地演示，最直接的是 fresh 重开当前 preset。`,
        executeMode: "bootstrap",
        executeKey: "",
        executeBootstrap: {
          demoBoot: true,
          fresh: true,
          liveBeta: true,
          scenarioTemplate: props.currentLiveBetaScenarioTemplate,
        },
        executeLabel: `重新 fresh 启动${props.currentLiveBetaLabel} supervised shell`,
      };
    }
    if (props.livePlaythroughAllowed) {
      return {
        chipLabel: "supervised shell",
        chipTone: "success",
        title: "运行 supervised review shell",
        detail: `当前 ${props.currentRuntimeRoleLabel} 已满足 shell 准入；如需直接本地演示，优先进入 supervised review shell。`,
        executeMode: "action",
        executeKey: "live-playthrough",
        executeBootstrap: null,
        executeLabel: "运行 supervised review shell",
      };
    }
    return {
      chipLabel: "one-shot",
      chipTone: "warn",
      title: "一键开始 bounded supervised smoke",
      detail: "当前 supervised shell 仍被 readiness gate 阻止；先跑 bounded supervised one-shot，最稳也最直接。",
      executeMode: "action",
      executeKey: "one-shot",
      executeBootstrap: null,
      executeLabel: "一键开始 bounded supervised smoke",
    };
  }

  function buildDashboardRecoveryLaneState(props) {
    const outcomeState = props.recoveryOutcome || null;
    if (
      props.pendingAction === "" &&
      props.tokenSurface.phase === "running" &&
      !outcomeState
    ) {
      return null;
    }
    const handoffActive = props.pendingAction !== "";
    let handoffLabel = "";
    let handoffTone = "warn";
    let handoffText = "";
    const handoffProvenanceText = props.recoveryCarryOverText || "";
    if (handoffActive) {
      if (props.pendingAction === "bootstrap") {
        handoffLabel = "fresh 重开中";
        handoffText =
          "恢复动作已发出，正在重新进入 fresh demo bootstrap；等待第一屏切到新的 session。";
      } else if (props.pendingAction === "continue") {
        handoffLabel = "继续切入中";
        handoffText =
          "恢复动作已发出，正在切入下一段 bounded batch；等待 checkpoint 与 observer 回填。";
      } else if (props.pendingAction === "live-playthrough") {
        handoffLabel = "supervised shell 切入中";
        handoffText =
          "恢复动作已发出，正在切入 supervised review shell；等待本轮结果与 ending judgment 收束，AI 草稿仍需人工审核。";
      } else if (props.pendingAction === "one-shot") {
        handoffLabel = "one-shot 切入中";
        handoffText =
          "恢复动作已发出，正在切入 bounded supervised smoke；等待 observer / recap 刷新。";
      } else {
        handoffLabel = "恢复动作已发出";
        handoffText = "恢复动作已发出；等待当前请求切入对应的同源链。";
      }
    }
    const primaryStopReasonText =
      props.tokenSurface.stop_reason_text ||
      props.observerSummary.stop_reason_text ||
      (props.sessionLoop && props.sessionLoop.batch_stop_reason_text) ||
      "";
    const hasProblemEnding =
      props.currentEndingJudgmentLabel === "停滞 / 未决" ||
      props.currentEndingJudgmentLabel === "崩坏 / 失败" ||
      props.currentEndingJudgmentLabel === "中止" ||
      props.currentEndingJudgmentLabel === "收尾待判定";
    const liveBetaBlocked = !props.livePlaythroughAllowed;
    const hasCurrentBlocker =
      Boolean(primaryStopReasonText) || liveBetaBlocked || hasProblemEnding;
    if (
      !liveBetaBlocked &&
      props.sessionLoop &&
      props.sessionLoop.can_continue &&
      !outcomeState
    ) {
      return null;
    }
    if (
      !liveBetaBlocked &&
      (props.currentEndingJudgmentLabel === "明确成功" ||
        props.currentEndingJudgmentLabel === "部分成功") &&
      !outcomeState
    ) {
      return null;
    }
    if (!hasCurrentBlocker && !outcomeState) {
      return null;
    }
    const latestRecapStrip = props.recapStrips.length
      ? props.recapStrips[props.recapStrips.length - 1]
      : null;
    let blockerLabel = "需要恢复";
    let blockerTone = "warn";
    let blockerText = primaryStopReasonText;
    if (primaryStopReasonText && primaryStopReasonText.includes("keeper-only")) {
      blockerLabel = "保护性中止";
      blockerTone = "danger";
      blockerText = "当前 run 因公开侧触碰 keeper-only 禁区而被保护性中止。";
    } else if (props.currentEndingJudgmentLabel === "中止") {
      blockerLabel = "保护性中止";
      blockerTone = "danger";
      blockerText = blockerText || "当前 run 已被保护性中止，不能直接继续沿用这次结果。";
    } else if (props.currentEndingJudgmentLabel === "崩坏 / 失败") {
      blockerLabel = "失败收尾";
      blockerTone = "danger";
      blockerText = blockerText || "当前 run 已落到失败收尾，需要先稳定局面再恢复推进。";
    } else if (props.currentEndingJudgmentLabel === "停滞 / 未决") {
      blockerLabel = "未决停滞";
      blockerTone = "warn";
      blockerText = blockerText || "当前 run 仍停在停滞 / 未决，暂时没有稳定收尾。";
    } else if (liveBetaBlocked) {
      blockerLabel =
        props.runtime.gate_status === "disabled"
          ? "准入未启用"
          : props.runtime.gate_status === "service_missing"
            ? "桥接缺失"
            : props.runtime.provider_kind === "llamacpp"
              ? "future seam 阻止"
              : props.runtime.provider_kind === "openai_compatible"
                ? "通用后端阻止"
                : "主线阻止";
      blockerTone = "warn";
        blockerText = props.runtime.gate_text || "当前 supervised review shell 仍未开放。";
    } else if (props.currentEndingJudgmentLabel === "收尾待判定") {
      blockerLabel = "待判定";
      blockerTone = "warn";
      blockerText = blockerText || "当前 run 已完成，但还没有形成稳定收尾。";
    }
    return {
      blockerLabel,
      blockerTone,
      blockerText,
      recapHintText: latestRecapStrip
        ? (latestRecapStrip.item_texts || []).join(" / ")
        : "",
      showBlockerSection: hasCurrentBlocker,
      recommendedActionTitle: props.primaryAction.title,
      recommendedActionDetail: props.primaryAction.detail,
      recommendedActionTone: props.primaryAction.chipTone || blockerTone,
      recommendedActionExecuteMode: props.primaryAction.executeMode || "none",
      recommendedActionKey: props.primaryAction.executeKey || "",
      recommendedActionBootstrap: props.primaryAction.executeBootstrap || null,
      recommendedActionButtonLabel:
        props.primaryAction.executeLabel || props.primaryAction.title,
      handoffActive,
      handoffLabel,
      handoffTone,
      handoffText,
      handoffProvenanceActive: Boolean(handoffActive && handoffProvenanceText),
      handoffProvenanceText,
      outcomeActive: Boolean(outcomeState),
      outcomeLabel: outcomeState ? outcomeState.outcomeLabel : "",
      outcomeTone: outcomeState ? outcomeState.outcomeTone : "",
      outcomeText: outcomeState ? outcomeState.outcomeText : "",
      outcomeHintText: outcomeState ? outcomeState.recapHintText : "",
      followThroughActive:
        Boolean(outcomeState) &&
        !handoffActive &&
        (props.primaryAction.executeMode || "none") !== "none",
      followThroughBreadcrumbActive:
        Boolean(outcomeState) &&
        !handoffActive &&
        (props.primaryAction.executeMode || "none") !== "none",
      followThroughBreadcrumbText: outcomeState
        ? `这一步承接：${outcomeState.outcomeLabel}`
        : "",
      followThroughTitle: props.primaryAction.title,
      followThroughDetail: props.primaryAction.detail,
      followThroughTone: props.primaryAction.chipTone || "",
      followThroughExecuteMode: props.primaryAction.executeMode || "none",
      followThroughExecuteKey: props.primaryAction.executeKey || "",
      followThroughExecuteBootstrap:
        props.primaryAction.executeBootstrap || null,
      followThroughButtonLabel:
        props.primaryAction.executeLabel || props.primaryAction.title,
    };
  }

  function buildDashboardRecoveryOutcomeLatchState(props) {
    const dashboardState = buildDashboardSessionState(props.shellState || {});
    const runtimeBridgeState = buildRuntimeBridgeState(dashboardState.runtime);
    const latestRecapStrip = dashboardState.recapStrips.length
      ? dashboardState.recapStrips[dashboardState.recapStrips.length - 1]
      : null;
    let outcomeLabel = "恢复结果已更新";
    let outcomeTone = "warn";
    let outcomeText = "";
    if (!dashboardState.livePlaythroughAllowed) {
      outcomeLabel =
        dashboardState.runtime.provider_kind === "ollama"
          ? "仍然阻塞"
          : "已回到 fail closed";
      outcomeTone =
        dashboardState.runtime.gate_status === "service_missing"
          ? "danger"
          : "warn";
      outcomeText =
        dashboardState.runtime.gate_text || "当前仍未切回 supervised review shell。";
    } else if (dashboardState.sessionLoop && dashboardState.sessionLoop.can_continue) {
      outcomeLabel = "已进入下一段";
      outcomeTone = "success";
      outcomeText =
        dashboardState.sessionLoop.loop_status_text ||
        "当前已回到 continuation-ready 状态，可继续下一段 bounded batch。";
    } else if (
      dashboardState.currentEndingJudgmentLabel === "明确成功" ||
      dashboardState.currentEndingJudgmentLabel === "部分成功"
    ) {
      outcomeLabel = "已完成当前收尾";
      outcomeTone = "success";
      outcomeText =
        ((dashboardState.observerSummary || {}).scenario_preset_ending || {})
          .recap ||
        dashboardState.tokenSurface.stop_reason_text ||
        "当前恢复已落成可展示的 demo 收尾。";
    } else if (dashboardState.currentEndingJudgmentLabel === "崩坏 / 失败") {
      outcomeLabel = "已落成失败收尾";
      outcomeTone = "danger";
      outcomeText =
        dashboardState.tokenSurface.stop_reason_text ||
        dashboardState.observerSummary.stop_reason_text ||
        "这次恢复已收束到失败收尾，当前不能当作稳定主线推进。";
    } else if (dashboardState.currentEndingJudgmentLabel === "中止") {
      outcomeLabel = "已落回保护性中止";
      outcomeTone = "danger";
      outcomeText =
        dashboardState.tokenSurface.stop_reason_text ||
        dashboardState.observerSummary.stop_reason_text ||
        "这次恢复仍被保护性中止，当前不能继续沿用这次结果。";
    } else if (
      dashboardState.currentEndingJudgmentLabel === "停滞 / 未决" ||
      dashboardState.currentEndingJudgmentLabel === "收尾待判定"
    ) {
      outcomeLabel = "仍未稳定收尾";
      outcomeTone = "warn";
      outcomeText =
        dashboardState.tokenSurface.stop_reason_text ||
        dashboardState.observerSummary.stop_reason_text ||
        "这次恢复已完成当前请求，但还没有形成稳定收尾。";
    } else if (props.submittedAction === "bootstrap") {
      outcomeLabel = "已切回主线";
      outcomeTone = "success";
      outcomeText = `当前已回到 ${dashboardState.currentLiveBetaLabel} fresh 起点；${runtimeBridgeState.currentRuntimeGateLabel}。`;
    } else if (dashboardState.currentRequestPhaseLabel === "已完成") {
      outcomeLabel = "已完成当前请求";
      outcomeTone = "success";
      outcomeText =
        dashboardState.tokenSurface.stop_reason_text ||
        dashboardState.tokenSurface.status_text ||
        "当前恢复动作已完成。";
    } else {
      outcomeLabel = "已切回主线";
      outcomeTone = "success";
      outcomeText = `当前已回到 ${runtimeBridgeState.currentRuntimeRoleLabel} / ${runtimeBridgeState.currentRuntimeGateLabel} 状态，可继续现场演示。`;
    }
    return {
      submittedAction: props.submittedAction || "",
      outcomeLabel,
      outcomeTone,
      outcomeText,
      recapHintText: latestRecapStrip
        ? (latestRecapStrip.item_texts || []).join(" / ")
        : "",
    };
  }

  function RuntimeCard(props) {
    const runtime = props.runtime || {};
    const runtimeBridgeState = buildRuntimeBridgeState(runtime);
    return h(
      Panel,
      {
        eyebrow: "Local Runtime",
        title: "Runtime / Local Backend Bridge",
        summary:
        "这是 internal supervised review shell。Local backend 只显示 readiness，不能绕过人工 review gate。",
      },
      h(
        "div",
        { className: "react-shell-runtime-role-row" },
        h(
          "div",
          { className: "react-shell-runtime-role-group" },
          h(
            "span",
            { className: "react-shell-runtime-role-caption" },
            "当前 backend 角色",
          ),
          h(Tag, {
            label: runtimeBridgeState.currentRuntimeRoleLabel,
            tone: runtimeBridgeState.currentRuntimeRoleTone,
          }),
        ),
        h(
          "div",
          { className: "react-shell-runtime-role-group" },
          h(
            "span",
            { className: "react-shell-runtime-role-caption" },
            "当前准入状态",
          ),
          h(Tag, {
            label: runtimeBridgeState.currentRuntimeGateLabel,
            tone: runtimeBridgeState.currentRuntimeGateTone,
          }),
        ),
      ),
      h(MetaList, {
        listKey: "runtime",
        items: [
          runtime.status_text,
          runtime.gate_text,
          runtime.detail_text,
          runtime.guidance_text,
        ],
      }),
    );
  }

  function TokenCard(props) {
    const tokenSurface = props.tokenSurface || {};
    return h(
      Panel,
      {
        eyebrow: "High-frequency Surface",
        title: "Supervised Request Token",
        summary: "当前请求状态继续复用既有 bounded request token wording；React 只接 UI，不改后端 runtime contract，AI 输出仍需人工审核。",
        tagLabel: tokenSurface.badge_label,
        tagTone: tokenSurface.badge_tone,
      },
      h(MetaList, {
        listKey: "token",
        items: [
          tokenSurface.status_text,
          tokenSurface.detail_text,
          tokenSurface.stop_reason_text,
          tokenSurface.runtime_text,
          tokenSurface.cancel_like_text,
        ],
      }),
    );
  }

  function SessionLoopCard(props) {
    const sessionLoop = props.sessionLoop;
    if (!sessionLoop) {
      return null;
    }
    return h(
      Panel,
      {
        eyebrow: "Continuation",
        title: "Bounded Supervised Session Loop",
        summary: "continuation checkpoint 继续复用后端单源 contract；React 只把它收进桌面壳的高频位，不自动审批。",
        tagLabel: sessionLoop.badge_label,
        tagTone: sessionLoop.badge_tone,
      },
      h(MetaList, {
        listKey: "session-loop",
        items: [
          sessionLoop.loop_status_text,
          sessionLoop.detail_text,
          sessionLoop.continuation_count_text,
          sessionLoop.turn_boundary_text,
          sessionLoop.batch_status_text,
          sessionLoop.batch_stop_reason_text,
          sessionLoop.batch_runtime_text,
        ],
      }),
    );
  }

  function ObserverCard(props) {
    const observer = props.observerSummary || {};
    const latestSnapshot = observer.latest_snapshot || null;
    const turnSnapshots = observer.turn_snapshots || [];
    return h(
      Panel,
      {
        eyebrow: "Observer",
        title: "Supervised Observer Summary",
        summary: observer.has_run_result
          ? "React 先接住 observer 的高频 summary / latest snapshot / per-turn snapshot 列表；更低频 legacy 细节仍保留 fallback。"
          : "当前还没有 run-local observer 结果；先从高频位观察 token / recall / session-loop，然后再触发 run。",
        tagLabel: observer.has_run_result ? "react observer" : "idle observer",
        tagTone: observer.has_run_result ? "warn" : "",
      },
      h(MetaList, {
        listKey: "observer",
        items: [
          observer.mode_text,
          observer.status_text,
          observer.stop_reason_text,
          observer.turn_count_text,
        ],
      }),
      latestSnapshot
        ? h(
            "article",
            { className: "react-shell-subcard" },
            h("h3", null, "最近一轮内部快照"),
            h(MetaList, {
              listKey: "latest-snapshot",
              items: [
                `阶段：${latestSnapshot.phase || ""}`,
                `run-local：${latestSnapshot.run_local_summary || ""}`,
                `continuity：${latestSnapshot.continuity_summary || ""}`,
                `finalized object：${latestSnapshot.finalized_kind || ""}`,
                `finalized 摘要：${latestSnapshot.finalized_text || ""}`,
                latestSnapshot.stop_reason || "",
              ],
            }),
          )
        : null,
      observer.scenario_preset_ending
        ? h(
            "article",
            { className: "react-shell-subcard" },
            h("h3", null, "Scenario Preset Ending"),
            h(MetaList, {
              listKey: "scenario-ending",
              items: [
                `${observer.scenario_preset_ending.preset_label}（${observer.scenario_preset_ending.preset_id}）`,
                `ending judgment：${observer.scenario_preset_ending.judgment_label}`,
                `ending reason：${observer.scenario_preset_ending.reason}`,
                `ending recap：${observer.scenario_preset_ending.recap}`,
              ],
            }),
          )
        : null,
      observer.summary_lines && observer.summary_lines.length
        ? h(
            "details",
            { className: "react-shell-details" },
            h("summary", null, "查看 run-local 收尾摘要"),
            h(MetaList, {
              listKey: "run-summary",
              items: observer.summary_lines,
            }),
          )
        : null,
      turnSnapshots.length
        ? h(
            "details",
            { className: "react-shell-details" },
            h("summary", null, `查看按轮 snapshot（${turnSnapshots.length}）`),
            h(
              "div",
              { className: "react-shell-snapshot-grid" },
              turnSnapshots.map((snapshot, index) =>
                h(
                  "article",
                  {
                    key: `turn-snapshot-${index}`,
                    className: "react-shell-subcard",
                  },
                  h("h3", null, snapshot.title || `第 ${index + 1} 轮快照`),
                  h(MetaList, {
                    listKey: `turn-snapshot-${index}`,
                    items: [
                      `阶段：${snapshot.phase || ""}`,
                      `run-local：${snapshot.run_local_summary || ""}`,
                      `continuity：${snapshot.continuity_summary || ""}`,
                      `finalized：${snapshot.finalized_kind || ""}`,
                      `摘要：${snapshot.finalized_text || ""}`,
                      snapshot.stop_reason || "",
                    ],
                  }),
                ),
              ),
            ),
          )
        : null,
    );
  }

  function ActionButton(props) {
    return h(
      "button",
      {
        type: "button",
        className: `react-shell-button ${props.variant || ""}`.trim(),
        onClick: props.onClick,
        disabled: props.disabled,
      },
      props.children,
    );
  }

  function DashboardCard(props) {
    const shellState = props.shellState;
    const dashboardState = buildDashboardSessionState(shellState);
    const runtimeBridgeState = buildRuntimeBridgeState(dashboardState.runtime);
    const options = shellState.investigator_options || [];
    const controlDefaults = shellState.control_defaults || {};
    const selectedInvestigatorId =
      props.formState.selectedInvestigatorId ||
      dashboardState.session.selected_investigator_id ||
      "";
    const primaryAction = buildDashboardPrimaryActionState({
      pendingAction: props.pendingAction,
      tokenSurface: dashboardState.tokenSurface,
      canContinue: Boolean(controlDefaults.can_continue),
      livePlaythroughAllowed: dashboardState.livePlaythroughAllowed,
      hasRunResult: dashboardState.hasRunResult,
      currentLiveBetaLabel: dashboardState.currentLiveBetaLabel,
      currentLiveBetaScenarioTemplate:
        dashboardState.currentLiveBetaScenarioTemplate,
      currentSessionLoopLabel: dashboardState.currentSessionLoopLabel,
      currentRuntimeRoleLabel: runtimeBridgeState.currentRuntimeRoleLabel,
    });
    const recoveryLane = buildDashboardRecoveryLaneState({
      pendingAction: props.pendingAction,
      tokenSurface: dashboardState.tokenSurface,
      observerSummary: dashboardState.observerSummary,
      sessionLoop: dashboardState.sessionLoop,
      runtime: dashboardState.runtime,
      livePlaythroughAllowed: dashboardState.livePlaythroughAllowed,
      currentEndingJudgmentLabel: dashboardState.currentEndingJudgmentLabel,
      recapStrips: dashboardState.recapStrips,
      primaryAction,
      recoveryOutcome: props.recoveryOutcome,
      recoveryCarryOverText: props.recoveryCarryOverText,
    });
    const runRecoveryExecute = function (executeMode, executeKey, executeBootstrap) {
      if (!recoveryLane || executeMode === "none") {
        return;
      }
      if (executeMode === "bootstrap" && executeBootstrap) {
        (props.onRecoveryBootstrap || props.onBootstrap)(executeBootstrap);
        return;
      }
      if (executeMode === "action" && executeKey) {
        (props.onRecoveryAction || props.onAction)(executeKey);
      }
    };
    const runRecoveryAction = function () {
      if (!recoveryLane) {
        return;
      }
      runRecoveryExecute(
        recoveryLane.recommendedActionExecuteMode,
        recoveryLane.recommendedActionKey,
        recoveryLane.recommendedActionBootstrap,
      );
    };
    const runRecoveryFollowThrough = function () {
      if (!recoveryLane) {
        return;
      }
      if (
        recoveryLane.followThroughExecuteMode === "bootstrap" &&
        recoveryLane.followThroughExecuteBootstrap
      ) {
        (props.onRecoveryBootstrap || props.onBootstrap)(
          recoveryLane.followThroughExecuteBootstrap,
          { carryOverText: recoveryLane.followThroughBreadcrumbText },
        );
        return;
      }
      if (
        recoveryLane.followThroughExecuteMode === "action" &&
        recoveryLane.followThroughExecuteKey
      ) {
        (props.onRecoveryAction || props.onAction)(
          recoveryLane.followThroughExecuteKey,
          { carryOverText: recoveryLane.followThroughBreadcrumbText },
        );
      }
    };
    const runPrimaryAction = function () {
      if (primaryAction.executeMode === "bootstrap" && primaryAction.executeBootstrap) {
        props.onBootstrap(primaryAction.executeBootstrap);
        return;
      }
      if (primaryAction.executeMode === "action" && primaryAction.executeKey) {
        props.onAction(primaryAction.executeKey);
      }
    };
    React.useEffect(
      function () {
        window.__cocReactShellRecoverySmoke = {
          recoveryLaneVisible: Boolean(recoveryLane),
          recoveryBlockerLabel: recoveryLane ? recoveryLane.blockerLabel : "",
          recoveryBlockerText: recoveryLane ? recoveryLane.blockerText : "",
          recoveryActionAvailable: Boolean(
            recoveryLane &&
              recoveryLane.recommendedActionExecuteMode !== "none",
          ),
          recoveryActionLabel: recoveryLane
            ? recoveryLane.recommendedActionButtonLabel
            : "",
          recoveryHandoffActive: Boolean(
            recoveryLane && recoveryLane.handoffActive,
          ),
          recoveryHandoffLabel: recoveryLane ? recoveryLane.handoffLabel : "",
          recoveryHandoffText: recoveryLane ? recoveryLane.handoffText : "",
          recoveryHandoffProvenanceText: recoveryLane
            ? recoveryLane.handoffProvenanceText
            : "",
          recoveryOutcomeActive: Boolean(
            recoveryLane && recoveryLane.outcomeActive,
          ),
          recoveryOutcomeLabel: recoveryLane ? recoveryLane.outcomeLabel : "",
          recoveryOutcomeText: recoveryLane ? recoveryLane.outcomeText : "",
          recoveryFollowThroughActive: Boolean(
            recoveryLane && recoveryLane.followThroughActive,
          ),
          recoveryFollowThroughLabel: recoveryLane
            ? recoveryLane.followThroughButtonLabel
            : "",
          recoveryFollowThroughBreadcrumbText: recoveryLane
            ? recoveryLane.followThroughBreadcrumbText
            : "",
          pendingActionKey: props.pendingAction || "",
          sessionLoopCanContinue: Boolean(
            dashboardState.sessionLoop && dashboardState.sessionLoop.can_continue,
          ),
          currentSessionLoopLabel:
            dashboardState.currentSessionLoopLabel || "",
          currentEndingLabel:
            dashboardState.currentEndingJudgmentLabel || "",
          primaryActionAvailable: (primaryAction.executeMode || "none") !== "none",
          primaryActionKey: primaryAction.executeKey || "",
          primaryActionLabel:
            primaryAction.executeLabel || primaryAction.title || "",
          clickRecoveryAction: function () {
            if (
              !recoveryLane ||
              recoveryLane.recommendedActionExecuteMode === "none" ||
              props.pendingAction !== ""
            ) {
              return false;
            }
            runRecoveryAction();
            return true;
          },
          clickFollowThroughAction: function () {
            if (
              !recoveryLane ||
              !recoveryLane.followThroughActive ||
              props.pendingAction !== ""
            ) {
              return false;
            }
            runRecoveryFollowThrough();
            return true;
          },
          clickPrimaryAction: function () {
            if (
              (primaryAction.executeMode || "none") === "none" ||
              props.pendingAction !== ""
            ) {
              return false;
            }
            runPrimaryAction();
            return true;
          },
        };
        return function () {
          window.__cocReactShellRecoverySmoke = null;
        };
      },
      [primaryAction, recoveryLane, props.pendingAction],
    );
    return h(
      Panel,
      {
        eyebrow: "KP Dashboard",
        title: "KP 第一屏工作台 Beta",
        summary:
          "第一屏先聚合当前 preset、runtime、最近 checkpoint 与下一步主操作；更低频 observer / token / runtime 细节继续下移。",
        tagLabel: "dashboard beta",
        tagTone: "warn",
      },
      h(
        "div",
        { className: "react-shell-dashboard-grid" },
        h(
          "div",
          { className: "react-shell-dashboard-main" },
          h(
            "article",
            { className: "react-shell-dashboard-next-action" },
            h(
              "p",
              { className: "react-shell-dashboard-caption" },
              "当前下一步主操作",
            ),
            h(
              "div",
              { className: "react-shell-dashboard-heading-row" },
              h("h3", null, primaryAction.title),
              h(Tag, {
                label: primaryAction.chipLabel,
                tone: primaryAction.chipTone,
              }),
            ),
            h(
              "p",
              { className: "react-shell-dashboard-detail" },
              primaryAction.detail,
            ),
          ),
          recoveryLane
            ? h(
                "article",
                {
                  className:
                    "react-shell-dashboard-subsection react-shell-dashboard-recovery-lane",
                },
                h(
                  "p",
                  { className: "react-shell-dashboard-caption" },
                  "当前恢复带",
                ),
                recoveryLane.showBlockerSection
                  ? [
                      h(
                        "div",
                        { className: "react-shell-dashboard-heading-row" },
                        h("h3", null, "当前为什么停在这里"),
                        h(Tag, {
                          label: recoveryLane.blockerLabel,
                          tone: recoveryLane.blockerTone,
                        }),
                      ),
                      h(
                        "p",
                        { className: "react-shell-dashboard-detail" },
                        recoveryLane.blockerText,
                      ),
                      recoveryLane.recapHintText
                        ? h(
                            "p",
                            { className: "react-shell-dashboard-recap-boundary" },
                            `最近 checkpoint：${recoveryLane.recapHintText}`,
                          )
                        : null,
                    ]
                  : null,
                recoveryLane.showBlockerSection || recoveryLane.handoffActive
                  ? h(
                      "div",
                      { className: "react-shell-dashboard-recovery-action" },
                      h(
                        "p",
                        { className: "react-shell-dashboard-caption" },
                        "单一推荐恢复动作",
                      ),
                      h(Tag, {
                        label: recoveryLane.recommendedActionTitle,
                        tone: recoveryLane.recommendedActionTone,
                      }),
                      h(
                        "p",
                        { className: "react-shell-dashboard-detail" },
                        recoveryLane.recommendedActionDetail,
                      ),
                      recoveryLane.recommendedActionExecuteMode !== "none"
                        ? h(
                            ActionButton,
                            {
                              variant: "primary",
                              disabled: props.pendingAction !== "",
                              onClick: runRecoveryAction,
                            },
                            recoveryLane.recommendedActionButtonLabel,
                          )
                        : null,
                      recoveryLane.handoffActive
                        ? h(
                            "div",
                            {
                              className:
                                "react-shell-dashboard-recovery-handoff",
                            },
                            h(
                              "p",
                              { className: "react-shell-dashboard-caption" },
                              "恢复动作执行中",
                            ),
                            h(Tag, {
                              label: recoveryLane.handoffLabel,
                              tone: recoveryLane.handoffTone,
                            }),
                            recoveryLane.handoffProvenanceActive
                              ? h(
                                  "p",
                                  {
                                    className:
                                      "react-shell-dashboard-recovery-breadcrumb",
                                  },
                                  recoveryLane.handoffProvenanceText,
                                )
                              : null,
                            h(
                              "p",
                              { className: "react-shell-dashboard-detail" },
                              recoveryLane.handoffText,
                            ),
                          )
                        : null,
                    )
                  : null,
                recoveryLane.outcomeActive
                  ? h(
                      "div",
                      { className: "react-shell-dashboard-recovery-outcome" },
                      h(
                        "p",
                        { className: "react-shell-dashboard-caption" },
                        "恢复结果回执",
                      ),
                      h(Tag, {
                        label: recoveryLane.outcomeLabel,
                        tone: recoveryLane.outcomeTone,
                      }),
                      h(
                        "p",
                        { className: "react-shell-dashboard-detail" },
                        recoveryLane.outcomeText,
                      ),
                      recoveryLane.outcomeHintText
                        ? h(
                            "p",
                            { className: "react-shell-dashboard-recap-boundary" },
                            `结果参考：${recoveryLane.outcomeHintText}`,
                          )
                        : null,
                      recoveryLane.followThroughActive
                        ? h(
                            "div",
                            {
                              className:
                                "react-shell-dashboard-recovery-follow-through",
                            },
                            h(
                              "p",
                              { className: "react-shell-dashboard-caption" },
                              "结果后继续下一步",
                            ),
                            h(Tag, {
                              label: recoveryLane.followThroughTitle,
                              tone: recoveryLane.followThroughTone,
                            }),
                            h(
                              "p",
                              { className: "react-shell-dashboard-detail" },
                              recoveryLane.followThroughDetail,
                            ),
                            recoveryLane.followThroughBreadcrumbActive
                              ? h(
                                  "p",
                                  {
                                    className:
                                      "react-shell-dashboard-recovery-breadcrumb",
                                  },
                                  recoveryLane.followThroughBreadcrumbText,
                                )
                              : null,
                            h(
                              ActionButton,
                              {
                                variant: "primary",
                                disabled: props.pendingAction !== "",
                                onClick: runRecoveryFollowThrough,
                              },
                              recoveryLane.followThroughButtonLabel,
                            ),
                          )
                        : null,
                    )
                  : null,
              )
            : null,
          h(
            "div",
            { className: "react-shell-dashboard-subsection" },
            h(
              "p",
              { className: "react-shell-dashboard-caption" },
              "操作参数",
            ),
            h(
              "div",
              { className: "react-shell-form-grid" },
              h(
                "label",
                { className: "react-shell-field" },
                h("span", null, "Investigator 视角"),
                h(
                  "select",
                  {
                    value: selectedInvestigatorId,
                    onChange: function (event) {
                      props.setFormState((current) => ({
                        ...current,
                        selectedInvestigatorId: event.target.value,
                      }));
                    },
                  },
                  options.map((option) =>
                    h(
                      "option",
                      { key: option.actor_id, value: option.actor_id },
                      option.display_name,
                    ),
                  ),
                ),
              ),
              h(
                "label",
                { className: "react-shell-field" },
                h("span", null, "最大轮数"),
                h("input", {
                  type: "number",
                  min: 1,
                  max: 10,
                  value: props.formState.maxTurns,
                  onChange: function (event) {
                    props.setFormState((current) => ({
                      ...current,
                      maxTurns: event.target.value,
                    }));
                  },
                }),
              ),
            ),
          ),
          h(
            "div",
            { className: "react-shell-dashboard-subsection" },
            h(
              "p",
              { className: "react-shell-dashboard-caption" },
              "常用操作",
            ),
            h(
              "div",
              { className: "react-shell-button-row" },
              h(
                ActionButton,
                {
                  variant: "primary",
                  disabled: props.pendingAction !== "",
                  onClick: function () {
                    props.onAction("one-shot");
                  },
                },
                props.pendingAction === "one-shot"
                  ? "bounded supervised smoke 运行中..."
                  : "一键开始 bounded supervised smoke",
              ),
              h(
                ActionButton,
                {
                  variant: "secondary",
                  disabled:
                    props.pendingAction !== "" ||
                    !dashboardState.livePlaythroughAllowed,
                  onClick: function () {
                    props.onAction("live-playthrough");
                  },
                },
                props.pendingAction === "live-playthrough"
                  ? "supervised shell 运行中..."
                  : dashboardState.livePlaythroughAllowed
                    ? "运行 supervised review shell"
                    : "supervised shell 已被 readiness gate 阻止",
              ),
              h(
                ActionButton,
                {
                  variant: "ghost",
                  disabled:
                    props.pendingAction !== "" || !Boolean(controlDefaults.can_continue),
                  onClick: function () {
                    props.onAction("continue");
                  },
                },
                props.pendingAction === "continue"
                  ? "继续中..."
                  : "继续下一段 bounded batch",
              ),
            ),
          ),
          h(
            "div",
            { className: "react-shell-dashboard-subsection" },
            h(
              "p",
              { className: "react-shell-dashboard-caption" },
              "切换 / 回看",
            ),
            h(
              "div",
              { className: "react-shell-button-row react-shell-button-row--secondary" },
              h(
                ActionButton,
                {
                  variant: "ghost",
                  disabled: props.pendingAction !== "",
                  onClick: function () {
                    props.onToggleLegacy();
                  },
                },
                props.showLegacy
                  ? "收起完整 Web Shell fallback"
                  : "显示完整 Web Shell fallback",
              ),
              h(
                ActionButton,
                {
                  variant: "ghost",
                  disabled:
                    props.pendingAction !== "" ||
                    !dashboardState.livePlaythroughAllowed,
                  onClick: function () {
                    props.onBootstrap({
                      demoBoot: true,
                      fresh: true,
                      liveBeta: true,
                      scenarioTemplate:
                        dashboardState.currentLiveBetaScenarioTemplate,
                    });
                  },
                },
                dashboardState.livePlaythroughAllowed
                  ? `重新 fresh 启动${dashboardState.currentLiveBetaLabel} supervised shell`
                  : "fresh supervised shell 当前不可运行",
              ),
              h(
                ActionButton,
                {
                  variant: "ghost",
                  disabled:
                    props.pendingAction !== "" ||
                    !dashboardState.livePlaythroughAllowed,
                  onClick: function () {
                    props.onBootstrap({
                      demoBoot: true,
                      fresh: true,
                      liveBeta: true,
                      scenarioTemplate:
                        dashboardState.alternateLiveBetaScenarioTemplate,
                    });
                  },
                },
                dashboardState.livePlaythroughAllowed
                  ? `切到${dashboardState.alternateLiveBetaLabel} supervised shell`
                  : `${dashboardState.alternateLiveBetaLabel} supervised shell 当前不可运行`,
              ),
              h(
                "a",
                {
                  className: "react-shell-link-button",
                  href: (shellState.actions || {}).session_overview_url || "#",
                },
                "Session Overview",
              ),
            ),
          ),
        ),
        h(
          "div",
          { className: "react-shell-dashboard-side" },
          h(
            "div",
            { className: "react-shell-dashboard-subsection" },
            h(
              "p",
              { className: "react-shell-dashboard-caption" },
              "当前局面",
            ),
            h(
              "div",
              { className: "react-shell-preset-badge-row" },
              h(
                "span",
                { className: "react-shell-preset-badge-caption" },
                "当前 demo preset",
              ),
              h(Tag, {
                label: dashboardState.currentPresetBadgeText,
                tone:
                  dashboardState.currentLiveBetaScenarioTemplate ===
                  "midnight_archive"
                    ? "warn"
                    : "success",
              }),
              h(Tag, {
                label: `当前收尾：${dashboardState.currentEndingJudgmentLabel}`,
                tone: dashboardState.currentEndingJudgmentTone,
              }),
              h(Tag, {
                label: `当前请求阶段：${dashboardState.currentRequestPhaseLabel}`,
                tone: dashboardState.currentRequestPhaseTone,
              }),
              h(Tag, {
                label: `当前 session loop：${dashboardState.currentSessionLoopLabel}`,
                tone: dashboardState.currentSessionLoopTone,
              }),
              h(
                "span",
                { className: "react-shell-preset-badge-code" },
                dashboardState.currentPresetSlug,
              ),
            ),
          ),
          h(
            "div",
            { className: "react-shell-dashboard-subsection" },
            h(
              "p",
              { className: "react-shell-dashboard-caption" },
              "当前 runtime / backend",
            ),
            h(
              "div",
              { className: "react-shell-runtime-role-row" },
              h(
                "div",
                { className: "react-shell-runtime-role-group" },
                h(
                  "span",
                  { className: "react-shell-runtime-role-caption" },
                  "当前 backend 角色",
                ),
                h(Tag, {
                  label: runtimeBridgeState.currentRuntimeRoleLabel,
                  tone: runtimeBridgeState.currentRuntimeRoleTone,
                }),
              ),
              h(
                "div",
                { className: "react-shell-runtime-role-group" },
                h(
                  "span",
                  { className: "react-shell-runtime-role-caption" },
                  "当前准入状态",
                ),
                h(Tag, {
                  label: runtimeBridgeState.currentRuntimeGateLabel,
                  tone: runtimeBridgeState.currentRuntimeGateTone,
                }),
              ),
            ),
          ),
          h(
            "div",
            { className: "react-shell-dashboard-subsection" },
            h(
              "p",
              { className: "react-shell-dashboard-caption" },
              "最近 checkpoint / recap",
            ),
            dashboardState.recapStrips.length
              ? h(
                  "div",
                  { className: "react-shell-dashboard-recap-grid" },
                  dashboardState.recapStrips.map((strip, index) =>
                    h(
                      "article",
                      {
                        key: strip.element_id || `dashboard-recap-${index}`,
                        className: "react-shell-dashboard-recap-card",
                      },
                      h(Tag, {
                        label: strip.tag_label || "checkpoint",
                        tone: strip.tag_tone || "",
                      }),
                      h(
                        "p",
                        { className: "react-shell-dashboard-recap-summary" },
                        (strip.item_texts || []).join(" / "),
                      ),
                      strip.boundary_text
                        ? h(
                            "p",
                            {
                              className:
                                "react-shell-dashboard-recap-boundary",
                            },
                            strip.boundary_text,
                          )
                        : null,
                    ),
                  ),
                )
              : h(
                  "p",
                  { className: "react-shell-empty" },
                  "当前还没有 checkpoint / recap strip；先触发 run 或 supervised shell。",
                ),
          ),
        ),
      ),
    );
  }

  function LegacyFallback(props) {
    const legacyUrl = ((props.shellState || {}).actions || {}).legacy_web_shell_url || "";
    if (!props.showLegacy || !legacyUrl) {
      return null;
    }
    return h(
      Panel,
      {
        eyebrow: "Legacy Fallback",
        title: "Server-rendered Web Shell",
        summary: "这是渐进式接管的 fallback：低频细节、完整 legacy observer 和旧表单结构仍保留在这里。",
        tagLabel: "fallback",
      },
      h(
        "iframe",
        {
          className: "react-shell-iframe",
          src: legacyUrl,
          title: "Legacy Web Shell Fallback",
        },
      ),
    );
  }

  function ShellHeader(props) {
    const shell = (props.shellState || {}).shell || {};
    const session = (props.shellState || {}).session || {};
    return h(
      "header",
      { className: "react-shell-hero" },
      h(
        "div",
        null,
        h("p", { className: "react-shell-kicker" }, shell.heading || "Electron React Renderer Shell"),
        h("h1", null, session.title || "CoC Runner React Shell"),
        h("p", { className: "react-shell-summary" }, shell.summary || ""),
      ),
      h(
        "div",
        { className: "react-shell-hero-meta" },
        h("strong", null, session.selected_investigator_label || "未选择调查员"),
        h("span", null, session.session_id || "未建立 session"),
        h("span", null, shell.boundary_text || ""),
      ),
    );
  }

  function NoticeStack(props) {
    const noticeText = (props.shellState || {}).notice || "";
    const detailText = (props.shellState || {}).detail || "";
    if (!noticeText && !detailText && !props.errorText) {
      return null;
    }
    return h(
      "div",
      { className: "react-shell-notice-stack" },
      props.errorText
        ? h("div", { className: "react-shell-notice react-shell-notice--error" }, props.errorText)
        : null,
      noticeText
        ? h("div", { className: "react-shell-notice react-shell-notice--info" }, noticeText)
        : null,
      detailText
        ? h("div", { className: "react-shell-notice react-shell-notice--warn" }, detailText)
        : null,
    );
  }

  function LoadingScreen() {
    return h(
      "main",
      { className: "react-shell-loading" },
      h("div", { className: "react-shell-spinner" }),
      h("p", null, "React renderer shell 正在接管当前高频 surface...")
    );
  }

  function App() {
    const bootstrap = React.useMemo(readBootstrapConfig, []);
    const [shellState, setShellState] = React.useState(null);
    const [loading, setLoading] = React.useState(true);
    const [errorText, setErrorText] = React.useState("");
    const [pendingAction, setPendingAction] = React.useState("");
    const [recoveryOutcome, setRecoveryOutcome] = React.useState(null);
    const [recoveryCarryOverText, setRecoveryCarryOverText] = React.useState("");
    const [showLegacy, setShowLegacy] = React.useState(false);
    const [formState, setFormState] = React.useState({
      selectedInvestigatorId: "",
      maxTurns: 2,
    });

    const syncFormState = React.useCallback(function (nextState) {
      const session = (nextState || {}).session || {};
      const defaults = (nextState || {}).control_defaults || {};
      setFormState((current) => ({
        selectedInvestigatorId:
          session.selected_investigator_id ||
          current.selectedInvestigatorId ||
          "",
        maxTurns: defaults.max_turns || current.maxTurns || 2,
      }));
    }, []);

    const updateSessionUrl = React.useCallback(function (nextState) {
      const actions = (nextState || {}).actions || {};
      if (actions.react_session_url) {
        window.history.replaceState({}, "", actions.react_session_url);
      }
      if ((nextState || {}).session) {
        document.title = `${nextState.session.title} React Shell`;
      }
    }, []);

    const loadState = React.useCallback(
      async function (stateUrl) {
        setLoading(true);
        setErrorText("");
        try {
          const nextState = await fetchJson(stateUrl);
          setShellState(nextState);
          syncFormState(nextState);
          updateSessionUrl(nextState);
        } catch (error) {
          setErrorText(error instanceof Error ? error.message : String(error));
        } finally {
          setLoading(false);
        }
      },
      [syncFormState, updateSessionUrl],
    );

    const runBootstrap = React.useCallback(
      async function (overrideFlags, options) {
        const isRecoveryLane = Boolean((options || {}).fromRecoveryLane);
        const carryOverText = (options || {}).carryOverText || "";
        setLoading(true);
        setPendingAction("bootstrap");
        setErrorText("");
        setRecoveryCarryOverText(carryOverText);
        setRecoveryOutcome(null);
        try {
          const nextState = await postForm(bootstrap.bootstrap_url, {
            demo_boot: (overrideFlags || {}).demoBoot ?? bootstrap.demo_boot ? "1" : "",
            fresh: (overrideFlags || {}).fresh ?? bootstrap.fresh ? "1" : "",
            live_beta: (overrideFlags || {}).liveBeta ?? bootstrap.live_beta ? "1" : "",
            scenario_template:
              (overrideFlags || {}).scenarioTemplate ?? bootstrap.scenario_template ?? "",
          });
          setShellState(nextState);
          syncFormState(nextState);
          updateSessionUrl(nextState);
          if (isRecoveryLane) {
            setRecoveryOutcome(
              buildDashboardRecoveryOutcomeLatchState({
                shellState: nextState,
                submittedAction: "bootstrap",
              }),
            );
          } else {
            setRecoveryOutcome(null);
          }
          setRecoveryCarryOverText("");
        } catch (error) {
          setErrorText(error instanceof Error ? error.message : String(error));
          setRecoveryCarryOverText("");
        } finally {
          setPendingAction("");
          setLoading(false);
        }
      },
      [bootstrap, syncFormState, updateSessionUrl],
    );

    const runAction = React.useCallback(
      async function (actionKey, options) {
        if (!shellState) {
          return;
        }
        const isRecoveryLane = Boolean((options || {}).fromRecoveryLane);
        const carryOverText = (options || {}).carryOverText || "";
        const actions = shellState.actions || {};
        const actionUrl =
          actionKey === "one-shot"
            ? actions.one_shot_url
            : actionKey === "live-playthrough"
              ? actions.live_playthrough_url
              : actions.continue_url;
        if (!actionUrl) {
          return;
        }
        setPendingAction(actionKey);
        setErrorText("");
        setRecoveryCarryOverText(carryOverText);
        setRecoveryOutcome(null);
        try {
          const nextState = await postForm(actionUrl, {
            demo_boot: "1",
            investigator_id:
              formState.selectedInvestigatorId ||
              ((shellState.session || {}).selected_investigator_id || ""),
            max_turns: formState.maxTurns,
          });
          setShellState(nextState);
          syncFormState(nextState);
          updateSessionUrl(nextState);
          if (isRecoveryLane) {
            setRecoveryOutcome(
              buildDashboardRecoveryOutcomeLatchState({
                shellState: nextState,
                submittedAction: actionKey,
              }),
            );
          } else {
            setRecoveryOutcome(null);
          }
          setRecoveryCarryOverText("");
        } catch (error) {
          setErrorText(error instanceof Error ? error.message : String(error));
          setRecoveryCarryOverText("");
        } finally {
          setPendingAction("");
        }
      },
      [formState, shellState, syncFormState, updateSessionUrl],
    );

    React.useEffect(
      function () {
        if (bootstrap.session_id) {
          loadState(bootstrap.state_url);
          return;
        }
        runBootstrap();
      },
      [bootstrap.session_id, bootstrap.state_url, loadState, runBootstrap],
    );

    React.useEffect(
      function () {
        updateGlobalReadyState(shellState, loading, errorText);
      },
      [shellState, loading, errorText],
    );

    if (loading && !shellState) {
      return h(LoadingScreen);
    }

    if (!shellState) {
      return h(
        "main",
        { className: "react-shell-app" },
        h(NoticeStack, { shellState: null, errorText }),
        h(
          Panel,
          {
            eyebrow: "Bootstrap",
            title: "React Shell 尚未就绪",
            summary: "当前还没有拿到 renderer shell state。可以重新执行一次 bootstrap。",
            tagLabel: "retry",
            tagTone: "warn",
          },
          h(
            ActionButton,
            {
              variant: "primary",
              onClick: function () {
                runBootstrap({
                  demoBoot: true,
                  fresh: true,
                  liveBeta: Boolean(bootstrap.live_beta),
                });
              },
            },
            "重新启动 React shell",
          ),
        ),
      );
    }

    return h(
      "main",
      { className: "react-shell-app", id: "experimental-react-shell-ready" },
      h(ShellHeader, { shellState }),
      h(NoticeStack, { shellState, errorText }),
      h(DashboardCard, {
        shellState,
        formState,
        setFormState,
        pendingAction,
        recoveryOutcome,
        recoveryCarryOverText,
        onAction: runAction,
        onBootstrap: runBootstrap,
        onRecoveryAction: function (actionKey, options) {
          runAction(actionKey, {
            fromRecoveryLane: true,
            carryOverText: (options || {}).carryOverText || "",
          });
        },
        onRecoveryBootstrap: function (overrideFlags, options) {
          runBootstrap(overrideFlags, {
            fromRecoveryLane: true,
            carryOverText: (options || {}).carryOverText || "",
          });
        },
        showLegacy,
        onToggleLegacy: function () {
          setShowLegacy((current) => !current);
        },
      }),
      h(
        "section",
        { className: "react-shell-grid" },
        h(
          "div",
          { className: "react-shell-column" },
          h(RuntimeCard, { runtime: shellState.runtime }),
          h(TokenCard, { tokenSurface: shellState.token_surface }),
          h(SessionLoopCard, { sessionLoop: shellState.session_loop }),
        ),
        h(
          "div",
          { className: "react-shell-column" },
          h(ObserverCard, { observerSummary: shellState.observer_summary }),
        ),
      ),
      h(LegacyFallback, { shellState, showLegacy }),
    );
  }

  ReactDOM.createRoot(document.getElementById("experimental-react-shell-root")).render(
    h(App),
  );
})();
