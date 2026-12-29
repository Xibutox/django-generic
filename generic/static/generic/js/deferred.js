/**
 * Deferred messages: what a page says once the work behind it is done.
 *
 * The page is drawn with a placeholder per message
 * (generic/components/deferred_messages.html):
 *
 *   <div class="callout callout--info deferred-message"
 *        data-deferred-url="/api/.../7/messages/stock/">...</div>
 *
 * Each is asked for once the page is there - and any added later, by a
 * tab or an Alpine template. One declared trigger="click"
 * (data-deferred-trigger="click") waits for its button instead, or for
 * any element of the page naming it:
 *
 *   <button type="button" data-deferred-ask="stock">Check</button>
 *
 * The answer is
 *
 *   {message, level, report, counts}     the message: drawn in place
 *   {empty: true}                        nothing to say: it goes
 *   202 {message, pending, operation}    worked out in the background:
 *                                        drawn when operation.finished
 *                                        names that run
 *
 * The report is drawn by Generic.operations.tree, the toast's own.
 * Every value reaches the page as text.
 *
 *   Generic.deferred.ask(element)        show the spinner, ask (again)
 *   Generic.deferred.load(element)       ask, as it is
 *
 * The element fires "generic:deferred" with the answer as its detail.
 * Once drawn, a message has a cross closing it (never while it is still
 * worked out); closed, it fires "generic:deferred-dismissed".
 *
 * Non-ASCII characters are written as \uXXXX escapes.
 */
(function (window, document) {
  "use strict";

  var Generic = (window.Generic = window.Generic || {});
  var t = Generic.t;

  var ICONS = {
    info: "info",
    success: "check_circle",
    warning: "warning",
    error: "error"
  };
  var CALLOUTS = {
    info: "info",
    success: "success",
    warning: "warning",
    error: "danger"
  };

  //: Placeholders waiting on a background run, by run id.
  var waiting = {};

  function el(tag, className, text) {
    var node = document.createElement(tag);

    if (className) {
      node.className = className;
    }

    if (text !== undefined && text !== null && text !== "") {
      node.textContent = String(text);
    }

    return node;
  }

  function icon(name) {
    var node = el("span", "icon material-symbols-outlined", name);

    node.setAttribute("aria-hidden", "true");

    return node;
  }

  function finish(element, answer) {
    element.dispatchEvent(
      new window.CustomEvent("generic:deferred", { bubbles: true, detail: answer })
    );
  }

  /** The message in place of the placeholder. */
  function draw(element, answer) {
    if (answer.empty) {
      finish(element, answer);
      element.remove();

      return;
    }

    var level = ICONS[answer.level] ? answer.level : "info";
    var body = el("div", "deferred-message__body");
    var content = el("div", "deferred-message__content");

    element.className = "callout callout--" + CALLOUTS[level] +
      " deferred-message deferred-message--" + level;
    element.setAttribute("role", level === "error" ? "alert" : "status");
    element.setAttribute("aria-busy", "false");
    element.textContent = "";
    element.appendChild(icon(ICONS[level]));
    content.appendChild(el("div", "deferred-message__text", answer.message));

    if ((answer.report || []).length && Generic.operations) {
      content.appendChild(Generic.operations.tree(answer.report, 0));
    }

    body.appendChild(content);
    element.appendChild(body);
    fold(content, body);

    // Asked for by a button: it may be asked for again.
    if (element.getAttribute("data-deferred-trigger") === "click") {
      body.appendChild(askButton(element, element.getAttribute("data-deferred-button") || t("Again")));
    }

    // Read, it may go: a cross, once there is something to close.
    element.appendChild(closeButton(element));
    finish(element, answer);
  }

  /**
   * A long message folded to its first lines, with a button to read the
   * rest: above a record, on a phone, a report of twenty lines would
   * push the record out of sight.
   */
  function fold(content, body) {
    content.classList.add("is-folded");

    // Nothing hidden: nothing to unfold.
    if (content.scrollHeight <= content.clientHeight + 1) {
      content.classList.remove("is-folded");

      return;
    }

    var button = el("button", "button button--sm button--ghost deferred-message__more");
    var id = "deferred-content-" + Math.random().toString(36).slice(2, 10);

    content.id = id;
    button.type = "button";
    button.setAttribute("aria-controls", id);

    function show(folded) {
      content.classList.toggle("is-folded", folded);
      button.setAttribute("aria-expanded", folded ? "false" : "true");
      button.textContent = folded ? t("Show more") : t("Show less");
    }

    button.addEventListener("click", function () {
      show(!content.classList.contains("is-folded"));
    });
    show(true);
    body.appendChild(button);
  }

  function closeButton(element) {
    var button = el("button", "icon-button icon-button--sm deferred-message__close");
    var cross = icon("close");

    cross.className += " icon--sm";
    button.type = "button";
    button.setAttribute("aria-label", t("Dismiss"));
    button.title = t("Dismiss");
    button.appendChild(cross);
    button.addEventListener("click", function () {
      element.dispatchEvent(
        new window.CustomEvent("generic:deferred-dismissed", { bubbles: true })
      );
      element.remove();
    });

    return button;
  }

  function askButton(element, label) {
    var button = el("button", "button button--sm button--ghost deferred-message__button", label);

    button.type = "button";
    button.addEventListener("click", function () {
      ask(element);
    });

    return button;
  }

  /** A message waiting for its button: the spinner, then the answer. */
  function ask(element) {
    var text = element.getAttribute("data-deferred-placeholder");
    var spinner = el("span", "spinner deferred-message__spinner");

    spinner.setAttribute("aria-hidden", "true");
    element.className = "callout callout--info deferred-message";
    element.setAttribute("role", "status");
    element.setAttribute("aria-busy", "true");
    element.textContent = "";
    element.appendChild(spinner);
    element.appendChild(el("span", "deferred-message__text", text || t("Working...")));

    return load(element);
  }

  /** A message on demand: its button, or any element naming it, asks. */
  function arm(element) {
    var button = element.querySelector(".deferred-message__button");
    var text = element.querySelector(".deferred-message__text");

    element.setAttribute("data-deferred-state", "ready");
    element.setAttribute("data-deferred-placeholder", text ? text.textContent : "");

    if (button) {
      element.setAttribute("data-deferred-button", button.textContent);
      button.addEventListener("click", function () {
        ask(element);
      });
    }
  }

  /** Still being worked out, elsewhere: say so, and wait for its run. */
  function wait(element, answer) {
    var text = element.querySelector(".deferred-message__text");
    var operation = answer.operation || {};

    if (text && answer.message) {
      text.textContent = answer.message;
    }

    if (!(Generic.config && Generic.config().websocketUrl)) {
      // Nothing will tell this page: the next one will have it.
      element.appendChild(
        el(
          "div",
          "deferred-message__note",
          t("It is worked out in the background: open the page again in a moment to read it.")
        )
      );

      return;
    }

    if (operation.id !== null && operation.id !== undefined) {
      waiting[operation.id] = element;
    }
  }

  function failed(element, error) {
    draw(element, {
      level: "error",
      message: (error && error.message) || t("This message could not be worked out.")
    });
  }

  function load(element) {
    var url = element.getAttribute("data-deferred-url");

    if (!url || !Generic.isSafeUrl(url)) {
      return null;
    }

    element.setAttribute("data-deferred-state", "asked");

    return Generic.api.get(url).then(
      function (answer) {
        if (answer && answer.pending) {
          wait(element, answer);
        } else {
          draw(element, answer || { empty: true });
        }
      },
      function (error) {
        failed(element, error);
      }
    );
  }

  /** Every placeholder in or under root not asked for yet. */
  function scan(root) {
    if (!root || root.nodeType !== 1) {
      return;
    }

    var found = root.matches("[data-deferred-url]")
      ? [root]
      : Array.prototype.slice.call(root.querySelectorAll("[data-deferred-url]"));

    found.forEach(function (element) {
      if (element.getAttribute("data-deferred-state")) {
        return;
      }

      if (element.getAttribute("data-deferred-trigger") === "click") {
        arm(element);
      } else {
        load(element);
      }
    });
  }

  /** A background run ended: its result is in the run's results. */
  function finished(payload) {
    var element = payload && waiting[payload.id];

    if (!element) {
      return;
    }

    delete waiting[payload.id];

    var answer = null;

    (payload.results || []).forEach(function (result) {
      if (result && result.deferred) {
        answer = result.deferred;
      }
    });

    if (answer) {
      draw(element, answer);
    } else {
      failed(element, { message: payload.error || payload.summary });
    }
  }

  /** <button data-deferred-ask="name">: asks for the message of that
   * name on this page, wherever the template put the button. */
  function onAsk(event) {
    var trigger = event.target.closest && event.target.closest("[data-deferred-ask]");

    if (!trigger) {
      return;
    }

    var name = trigger.getAttribute("data-deferred-ask");

    Array.prototype.forEach.call(
      document.querySelectorAll("[data-deferred-name]"),
      function (element) {
        if (element.getAttribute("data-deferred-name") === name) {
          ask(element);
        }
      }
    );
  }

  Generic.ready(function () {
    scan(document.body);
    document.addEventListener("click", onAsk);

    if (window.MutationObserver) {
      new window.MutationObserver(function (records) {
        records.forEach(function (record) {
          Array.prototype.forEach.call(record.addedNodes, scan);
        });
      }).observe(document.body, { childList: true, subtree: true });
    }

    if (Generic.events && typeof Generic.events.on === "function") {
      Generic.events.on("operation.finished", finished);
    }
  });

  Generic.deferred = {
    ask: ask,
    load: load,
    scan: scan
  };
})(window, document);
