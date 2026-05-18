(function () {
  function debounce(fn, wait) {
    let timer = null;
    return function debounced() {
      const ctx = this;
      const args = arguments;
      clearTimeout(timer);
      timer = setTimeout(function () {
        fn.apply(ctx, args);
      }, wait);
    };
  }

  function extractId(value) {
    if (!value) return "";
    const match = String(value).trim().match(/^#?(\d+)/);
    return match ? match[1] : "";
  }

  function closeDropdown(dropdown) {
    if (!dropdown) return;
    dropdown.innerHTML = "";
    dropdown.style.display = "none";
  }

  function ensureDropdown(input) {
    const wrapper = document.createElement("div");
    wrapper.style.position = "relative";
    input.parentNode.insertBefore(wrapper, input);
    wrapper.appendChild(input);

    const dropdown = document.createElement("div");
    dropdown.className = "member-search-dropdown list-group position-absolute w-100";
    dropdown.style.zIndex = "1000";
    dropdown.style.top = "100%";
    dropdown.style.left = "0";
    dropdown.style.display = "none";
    dropdown.style.maxHeight = "220px";
    dropdown.style.overflowY = "auto";
    dropdown.style.border = "1px solid #dee2e6";
    dropdown.style.background = "#fff";
    dropdown.style.borderRadius = "0 0 6px 6px";
    dropdown.style.boxShadow = "0 4px 10px rgba(0, 0, 0, 0.08)";
    wrapper.appendChild(dropdown);
    return dropdown;
  }

  function attachSearch(input) {
    const searchUrl = input.getAttribute("data-search-url");
    if (!searchUrl) return;

    const targetSelector = input.getAttribute("data-target-hidden");
    const hiddenTarget = targetSelector ? document.querySelector(targetSelector) : null;
    const dropdown = ensureDropdown(input);

    const syncHidden = function () {
      if (!hiddenTarget) return;
      hiddenTarget.value = extractId(input.value);
    };

    const renderResults = function (results) {
      dropdown.innerHTML = "";
      if (!results || !results.length) {
        closeDropdown(dropdown);
        return;
      }

      results.forEach(function (item) {
        const row = document.createElement("button");
        row.type = "button";
        row.className = "list-group-item list-group-item-action";
        row.textContent = item.label;
        row.addEventListener("click", function () {
          input.value = item.label;
          if (hiddenTarget) hiddenTarget.value = String(item.id);
          closeDropdown(dropdown);
        });
        dropdown.appendChild(row);
      });

      dropdown.style.display = "block";
    };

    const fetchResults = debounce(function () {
      const query = input.value.trim();
      if (!query) {
        closeDropdown(dropdown);
        if (hiddenTarget) hiddenTarget.value = "";
        return;
      }

      fetch(searchUrl + "?q=" + encodeURIComponent(query) + "&limit=20")
        .then(function (response) {
          if (!response.ok) {
            throw new Error("search request failed");
          }
          return response.json();
        })
        .then(function (payload) {
          renderResults(payload.results || []);
          syncHidden();
        })
        .catch(function () {
          closeDropdown(dropdown);
        });
    }, 220);

    input.addEventListener("input", function () {
      syncHidden();
      fetchResults();
    });

    input.addEventListener("blur", function () {
      setTimeout(function () {
        syncHidden();
        closeDropdown(dropdown);
      }, 120);
    });

    input.addEventListener("focus", function () {
      if (input.value.trim()) {
        fetchResults();
      }
    });

    if (hiddenTarget && hiddenTarget.value && !input.value) {
      input.value = "#" + hiddenTarget.value;
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    const inputs = document.querySelectorAll(".js-member-search-input");
    inputs.forEach(attachSearch);
  });
})();
