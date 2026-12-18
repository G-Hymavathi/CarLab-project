
/* ==========================================
   1. DOM ELEMENTS
   ========================================== */

const conceptForm = document.getElementById("conceptForm");
const generateBtn = document.getElementById("generateBtn");
const formError = document.getElementById("formError");

const captchaModal = document.getElementById("captchaModal");
const captchaContainer = document.getElementById("hcaptchaWidget");
const cancelCaptcha = document.getElementById("cancelCaptcha");

const aiImage = document.getElementById("conceptImage");

const emptyState = document.getElementById("emptyState");
const loadingState = document.getElementById("loadingState");
const resultState = document.getElementById("resultState");

const loaderText = document.getElementById("loaderText");


/* ==========================================
   2. GLOBAL STATE
   ========================================== */

let captchaWidgetId = null;
let captchaInitializing = false;
let captchaRetryCount = 0;

let lastImagePrompt = "";
let lastFallbackUrl = "";

let imageStatus = null;
let regenerateImageBtn = null;


/* ==========================================
   3. OUTPUT PANEL
   ========================================== */

function setUI(state) {
    emptyState?.classList.toggle("hidden", state !== "empty");
    loadingState?.classList.toggle("hidden", state !== "loading");
    resultState?.classList.toggle("hidden", state !== "result");
}

function setStage(stage) {
    const stages = {
        groq: "Generating your car concept...",
        hf: "Creating your AI car image..."
    };

    if (loaderText) {
        loaderText.textContent = stages[stage] || "Processing...";
    }
}


/* ==========================================
   4. IMAGE CONTROLS
   ========================================== */

function setupImageControls() {
    if (!aiImage) {
        console.error("conceptImage element not found.");
        return;
    }

    const renderCard = aiImage.closest(".render-card");

    if (!renderCard) {
        console.error("render-card element not found.");
        return;
    }

    imageStatus = document.getElementById("imageStatus");
    regenerateImageBtn = document.getElementById("regenerateImageBtn");

    if (!imageStatus) {
        imageStatus = document.createElement("p");
        imageStatus.id = "imageStatus";
        imageStatus.className = "image-status hidden";
        renderCard.appendChild(imageStatus);
    }

    if (!regenerateImageBtn) {
        regenerateImageBtn = document.createElement("button");
        regenerateImageBtn.type = "button";
        regenerateImageBtn.id = "regenerateImageBtn";
        regenerateImageBtn.className = "btn btn-primary hidden";
        regenerateImageBtn.textContent = "Regenerate Image";
        renderCard.appendChild(regenerateImageBtn);
    }

    regenerateImageBtn.addEventListener("click", async () => {
        if (!lastImagePrompt) {
            showImgError("No image prompt is available.");
            return;
        }

        await fetchImage(lastImagePrompt, lastFallbackUrl);
    });
}


function showImgLoading() {
    if (imageStatus) {
        imageStatus.textContent = "Generating your AI car image...";
        imageStatus.classList.remove("hidden");
    }

    aiImage?.classList.add("hidden");
    regenerateImageBtn?.classList.add("hidden");
}


function showImgResult(url) {
    if (!aiImage || !url) {
        showImgError("Image URL is missing.");
        return;
    }

    console.log("Loading generated image:", url);

    if (imageStatus) {
        imageStatus.textContent = "Loading generated image...";
        imageStatus.classList.remove("hidden");
    }

    aiImage.classList.add("hidden");

    aiImage.onload = () => {
        console.log("Image loaded successfully.");

        aiImage.classList.remove("hidden");
        imageStatus?.classList.add("hidden");
        regenerateImageBtn?.classList.remove("hidden");
    };

    aiImage.onerror = () => {
        console.error("Image URL could not be loaded.");

        showImgError(
            "The image service is temporarily unavailable. Your car concept is still available."
        );
    };

    aiImage.src = url;

    if (aiImage.complete && aiImage.naturalWidth > 0) {
        aiImage.onload();
    }
}


function showImgError(message) {
    aiImage?.classList.add("hidden");

    if (imageStatus) {
        imageStatus.textContent =
            message || "Image generation failed.";

        imageStatus.classList.remove("hidden");
    }

    regenerateImageBtn?.classList.remove("hidden");
}


/* ==========================================
   5. COLLECT USER PREFERENCES
   ========================================== */

function collectPrefs() {
    if (!conceptForm) {
        throw new Error("Concept form not found.");
    }

    const formData = new FormData(conceptForm);

    return {
        style: formData.get("style") || "",
        material: formData.get("material") || "",
        occasion: formData.get("occasion") || "",
        primary_color: formData.get("primary_color") || "",
        accent_color: formData.get("accent_color") || "",
        inspiration: formData.get("inspiration") || ""
    };
}


/* ==========================================
   6. SAFE RENDERING HELPERS
   ========================================== */

function setText(id, value, fallback = "—") {
    const element = document.getElementById(id);

    if (element) {
        element.textContent = value ?? fallback;
    }
}


function renderList(id, items) {
    const container = document.getElementById(id);

    if (!container) return;

    container.replaceChildren();

    if (!Array.isArray(items)) return;

    items.forEach(item => {
        const li = document.createElement("li");

        li.textContent =
            typeof item === "string"
                ? item
                : JSON.stringify(item);

        container.appendChild(li);
    });
}


function renderTags(id, items) {
    const container = document.getElementById(id);

    if (!container) return;

    container.replaceChildren();

    if (!Array.isArray(items)) return;

    items.forEach(item => {
        const tag = document.createElement("span");

        tag.className = "tag";

        tag.textContent =
            typeof item === "string"
                ? item
                : JSON.stringify(item);

        container.appendChild(tag);
    });
}


/* ==========================================
   7. COLORWAY EXPLORER
   ========================================== */

function renderColorways(colorways) {
    const buttonsContainer =
        document.getElementById("swatchButtons");

    const previewContainer =
        document.getElementById("carSvgMount");

    if (!buttonsContainer || !previewContainer) {
        console.warn("Colorway explorer elements not found.");
        return;
    }

    buttonsContainer.replaceChildren();
    previewContainer.replaceChildren();

    if (!Array.isArray(colorways) || colorways.length === 0) {
        previewContainer.textContent = "No colorways available.";
        return;
    }

    function validColor(value, fallback) {
        return typeof value === "string" &&
            /^#[0-9a-fA-F]{6}$/.test(value)
            ? value
            : fallback;
    }

    function selectColorway(colorway, selectedButton) {
        buttonsContainer.querySelectorAll("button").forEach(button => {
            button.classList.remove("active");
        });

        selectedButton.classList.add("active");

        previewContainer.replaceChildren();

        const title = document.createElement("h3");
        title.textContent = colorway.name || "Colorway";

        const preview = document.createElement("div");
        preview.className = "colorway-preview";

        const samples = [
            {
                name: "Body",
                color: validColor(colorway.body, "#1d4ed8")
            },
            {
                name: "Accent",
                color: validColor(colorway.accent, "#f97316")
            },
            {
                name: "Cabin",
                color: validColor(colorway.cabin, "#d9dce5")
            },
            {
                name: "Wheels",
                color: validColor(colorway.wheels, "#1b1e28")
            }
        ];

        samples.forEach(sample => {
            const element = document.createElement("div");

            element.className = "colorway-sample";
            element.style.backgroundColor = sample.color;

            const label = document.createElement("span");
            label.textContent = sample.name;

            element.appendChild(label);
            preview.appendChild(element);
        });

        previewContainer.append(title, preview);
    }

    colorways.forEach((colorway, index) => {
        const button = document.createElement("button");

        button.type = "button";
        button.className = "swatch-btn";

        button.title = colorway.name || `Colorway ${index + 1}`;

        button.setAttribute(
            "aria-label",
            colorway.name || `Colorway ${index + 1}`
        );

        button.style.backgroundColor =
            validColor(colorway.body, "#1d4ed8");

        button.addEventListener("click", () => {
            selectColorway(colorway, button);
        });

        buttonsContainer.appendChild(button);

        if (index === 0) {
            selectColorway(colorway, button);
        }
    });
}


/* ==========================================
   8. RENDER GENERATED CONCEPT
   ========================================== */

function renderConcept(concept) {
    console.log("Rendering concept:", concept);

    if (!concept || typeof concept !== "object") {
        throw new Error("Invalid concept data received.");
    }

    setText("carName", concept.name);
    setText("tagline", concept.tagline);
    setText("retailPrice", concept.retail_price);
    setText("description", concept.description);
    setText("powertrain", concept.powertrain);
    setText("cockpitTheme", concept.cockpit_theme);
    setText("targetDriver", concept.target_driver);

    renderList("materials", concept.materials);
    renderList("features", concept.features);
    renderTags("styleTags", concept.style_tags);

    window.currentConcept = concept;

    lastImagePrompt = concept.image_prompt || "";
    lastFallbackUrl = concept.image_url || "";

    renderColorways(concept.colorways);
}


/* ==========================================
   9. GENERATE AI IMAGE
   ========================================== */

async function fetchImage(imagePrompt, fallbackUrl = "") {

    if (!aiImage) {
        console.error("conceptImage element not found.");
        return;
    }

    if (!imagePrompt) {
        showImgError("Image prompt is missing.");
        return;
    }

    showImgLoading();

    try {
        console.log("Requesting AI image...");

        const response = await fetch("/generate-image", {
            method: "POST",

            headers: {
                "Content-Type": "application/json"
            },

            body: JSON.stringify({
                image_prompt: imagePrompt,
                fallback_url: fallbackUrl
            })
        });

        const data = await response.json();

        console.log("Image API response:", data);

        if (!response.ok || !data.success || !data.image_url) {
            throw new Error(
                data.error || "Image generation failed."
            );
        }

        showImgResult(data.image_url);

    } catch (error) {
        console.error("Image generation error:", error);
        
        showImgError(
            "Unable to generate the image right now. Please try again."
        );
    }
}


/* ==========================================
   10. GENERATE CAR CONCEPT
   ========================================== */

async function runGeneration(token) {

    if (!token) {
        if (formError) {
            formError.textContent =
                "Please complete CAPTCHA verification.";

            formError.classList.remove("hidden");
        }

        return;
    }

    if (generateBtn) {
        generateBtn.disabled = true;
    }

    if (formError) {
        formError.textContent = "";
        formError.classList.add("hidden");
    }

    setUI("loading");
    setStage("groq");

    try {
        const prefs = collectPrefs();

        const response = await fetch("/generate", {
            method: "POST",

            headers: {
                "Content-Type": "application/json"
            },

            body: JSON.stringify({
                ...prefs,
                "h-captcha-response": token
            })
        });

        const data = await response.json();

        console.log("Generate API response:", data);

        if (
            !response.ok ||
            data.success === false ||
            data.error
        ) {
            throw new Error(
                data.error || "Concept generation failed."
            );
        }

        if (!data.concept) {
            throw new Error(
                "No concept was returned by the server."
            );
        }

        // Render concept before attempting image generation.
        renderConcept(data.concept);

        console.log("Concept rendered successfully.");

        // Show the result panel immediately.
        setUI("result");

        console.log("Result panel activated.");

        // Generate the image independently.
        // An image failure must not hide the concept.
        fetchImage(
            data.concept.image_prompt,
            data.concept.image_url
        );

    } catch (error) {
        console.error("Concept generation error:", error);

        setUI("empty");

        if (formError) {
            formError.textContent =
                error.message || "Something went wrong.";

            formError.classList.remove("hidden");
        }

    } finally {

        if (generateBtn) {
            generateBtn.disabled = false;
        }

        if (
            typeof hcaptcha !== "undefined" &&
            captchaWidgetId !== null
        ) {
            hcaptcha.reset(captchaWidgetId);
        }
    }
}


/* ==========================================
   11. CAPTCHA MODAL
   ========================================== */

function openCaptchaModal() {

    if (!captchaModal) {
        console.error("CAPTCHA modal not found.");
        return;
    }

    captchaModal.classList.remove("hidden");
    captchaModal.setAttribute("aria-hidden", "false");

    const initialized = initCaptcha();

    if (!initialized) {
        waitForCaptcha();
    }
}


function closeCaptchaModal() {
    captchaModal?.classList.add("hidden");

    captchaModal?.setAttribute("aria-hidden", "true");
}



/* ==========================================
   12. INITIALIZE HCAPTCHA
   ========================================== */

function initCaptcha() {

    if (typeof window.hcaptcha === "undefined") {
        console.warn("hCaptcha API is not available yet.");
        return false;
    }

    if (captchaWidgetId !== null) {
        return true;
    }

    if (!captchaContainer) {
        console.error("hCaptcha container not found.");
        return false;
    }

    if (!window.HCAPTCHA_SITE_KEY) {
        console.error("hCaptcha site key is missing.");

        if (formError) {
            formError.textContent =
                "CAPTCHA site key is missing. Check your .env file.";

            formError.classList.remove("hidden");
        }

        return false;
    }

    try {

        captchaWidgetId = window.hcaptcha.render(
            captchaContainer,
            {
                sitekey: window.HCAPTCHA_SITE_KEY,

                callback: function (token) {
                    console.log("CAPTCHA verification completed.");

                    closeCaptchaModal();
                    runGeneration(token);
                },

                "expired-callback": function () {
                    console.warn("CAPTCHA token expired.");

                    if (formError) {
                        formError.textContent =
                            "Verification expired. Please verify again.";

                        formError.classList.remove("hidden");
                    }
                },

                "error-callback": function (error) {
                    console.error("CAPTCHA error:", error);

                    if (formError) {
                        formError.textContent =
                            "CAPTCHA failed to load. Please try again.";

                        formError.classList.remove("hidden");
                    }
                }
            }
        );

        console.log("hCaptcha widget rendered:", captchaWidgetId);

        return true;

    } catch (error) {

        console.error("CAPTCHA rendering failed:", error);

        return false;
    }
}


/* ==========================================
   13. HCAPTCHA SCRIPT CALLBACK
   ========================================== */

window.addEventListener("hcaptcha-api-ready", function () {

    console.log("hCaptcha API ready.");

    if (captchaModal && !captchaModal.classList.contains("hidden")) {
        initCaptcha();
    }

});



/* ==========================================
   14. FORM SUBMISSION
   ========================================== */

conceptForm?.addEventListener("submit", event => {

    event.preventDefault();

    if (formError) {
        formError.textContent = "";
        formError.classList.add("hidden");
    }

    if (!conceptForm.checkValidity()) {
        conceptForm.reportValidity();
        return;
    }

    openCaptchaModal();
});


/* ==========================================
   15. CANCEL CAPTCHA
   ========================================== */

cancelCaptcha?.addEventListener("click", () => {

    closeCaptchaModal();

    if (
        typeof hcaptcha !== "undefined" &&
        captchaWidgetId !== null
    ) {
        hcaptcha.reset(captchaWidgetId);
    }
});


/* ==========================================
   16. INITIALIZE STUDIO
   ========================================== */

function initializeStudio() {

    setupImageControls();

    setUI("empty");

    console.log(
        "AI Car Concept Lab initialized successfully."
    );
}

initializeStudio();
