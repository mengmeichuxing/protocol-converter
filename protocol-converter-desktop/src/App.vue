<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue";
import { invoke, isTauri } from "@tauri-apps/api/core";
import { confirm, message, open as openDialog } from "@tauri-apps/plugin-dialog";
import { openPath } from "@tauri-apps/plugin-opener";

type ToastKind = "info" | "success" | "warning";
type DeviceState = "ready" | "attention" | "draft";
type EditorMode = "create" | "edit";

interface WorkspaceDefaults {
  protocolDir: string;
  outputDir: string;
}

interface BridgeDevice {
  source_path: string;
  channel_name: string;
  com_no: string;
  rtu_name: string;
  rtu_address: string;
  rtu_protocol: string;
  total_points: number;
  yc_points: number;
  yx_points: number;
  _auto_assignment: boolean;
}

interface DeviceItem {
  id: string;
  sourcePath: string;
  channelName: string;
  comNo: string;
  rtuName: string;
  rtuAddress: string;
  rtuProtocol: string;
  totalPoints: number;
  ycPoints: number;
  yxPoints: number;
  autoAssignment: boolean;
}

interface SuggestedDevice {
  sourcePath: string;
  channelName: string;
  comNo: string;
  rtuName: string;
  rtuAddress: string;
  rtuProtocol: string;
  totalPoints: number;
  ycPoints: number;
  yxPoints: number;
}

interface ImportResult {
  devices: BridgeDevice[];
  importedCount: number;
  pointTableFilenames: string[];
  suggestedOutputDir: string | null;
}

interface GenerateResult {
  cfgPath: string;
  pointTables: string[];
  pointTableFilenames: string[];
}

interface PointTablePreviewResult {
  pointTableFilenames: string[];
}

interface PersistedState {
  protocolDir: string;
  outputDir: string;
  devices: DeviceItem[];
  pointTableFilenames: string[];
  lastGenerateResult: GenerateResult | null;
}

interface ToastMessage {
  kind: ToastKind;
  text: string;
}

interface EditorForm {
  sourcePath: string;
  channelName: string;
  comNo: string;
  rtuName: string;
  rtuAddress: string;
  rtuProtocol: string;
  totalPoints: number;
  ycPoints: number;
  yxPoints: number;
}

const STORAGE_KEY = "protocol-converter-desktop-state-v1";

const workspaceDefaults = ref<WorkspaceDefaults>({
  protocolDir: "",
  outputDir: "",
});

const protocolDir = ref("");
const outputDir = ref("");
const devices = ref<DeviceItem[]>([]);
const pointTableFilenames = ref<string[]>([]);
const lastGenerateResult = ref<GenerateResult | null>(null);
const selectedDeviceId = ref("");
const busyText = ref("");
const toast = ref<ToastMessage | null>(null);

const editorOpen = ref(false);
const editorMode = ref<EditorMode>("create");
const editorIndex = ref<number | null>(null);
const editorError = ref("");
const editorLoading = ref(false);
const editorRecommendation = ref<SuggestedDevice | null>(null);
const editorForm = reactive<EditorForm>(emptyEditorForm());

let toastTimer: number | undefined;

function emptyEditorForm(): EditorForm {
  return {
    sourcePath: "",
    channelName: "",
    comNo: "",
    rtuName: "",
    rtuAddress: "",
    rtuProtocol: "",
    totalPoints: 0,
    ycPoints: 0,
    yxPoints: 0,
  };
}

function createDeviceId() {
  return `device-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function deviceFingerprintBridge(device: BridgeDevice) {
  return [
    device.source_path,
    device.channel_name,
    device.com_no,
    device.rtu_name,
    device.rtu_address,
  ]
    .join("|")
    .toLowerCase();
}

function deviceFingerprint(device: DeviceItem) {
  return [
    device.sourcePath,
    device.channelName,
    device.comNo,
    device.rtuName,
    device.rtuAddress,
  ]
    .join("|")
    .toLowerCase();
}

function fromBridgeDevice(device: BridgeDevice, id?: string): DeviceItem {
  return {
    id: id ?? createDeviceId(),
    sourcePath: device.source_path,
    channelName: device.channel_name,
    comNo: device.com_no,
    rtuName: device.rtu_name,
    rtuAddress: device.rtu_address,
    rtuProtocol: device.rtu_protocol,
    totalPoints: Number(device.total_points || 0),
    ycPoints: Number(device.yc_points || 0),
    yxPoints: Number(device.yx_points || 0),
    autoAssignment: Boolean(device._auto_assignment),
  };
}

function hydrateDevices(nextDevices: BridgeDevice[], previousDevices: DeviceItem[] = []) {
  const previousIds = new Map(
    previousDevices.map((device) => [deviceFingerprint(device), device.id]),
  );
  return nextDevices.map((device) =>
    fromBridgeDevice(device, previousIds.get(deviceFingerprintBridge(device))),
  );
}

function toBridgeDevice(device: DeviceItem): BridgeDevice {
  return {
    source_path: device.sourcePath,
    channel_name: device.channelName,
    com_no: device.comNo,
    rtu_name: device.rtuName,
    rtu_address: device.rtuAddress,
    rtu_protocol: device.rtuProtocol,
    total_points: device.totalPoints,
    yc_points: device.ycPoints,
    yx_points: device.yxPoints,
    _auto_assignment: device.autoAssignment,
  };
}

function pushToast(text: string, kind: ToastKind = "info") {
  if (toastTimer) {
    window.clearTimeout(toastTimer);
  }
  toast.value = { text, kind };
  toastTimer = window.setTimeout(() => {
    toast.value = null;
  }, 2800);
}

function formatError(error: unknown) {
  if (error instanceof Error) {
    return error.message;
  }
  return String(error);
}

function deviceFileName(device: DeviceItem) {
  return device.sourcePath.split(/[\\/]/).pop() ?? device.sourcePath;
}

function deviceState(device: DeviceItem): DeviceState {
  if (!device.sourcePath || !device.rtuName || !device.rtuProtocol) {
    return "draft";
  }
  if (device.totalPoints <= 0) {
    return "attention";
  }
  return "ready";
}

function stateLabel(state: DeviceState) {
  if (state === "ready") {
    return "就绪";
  }
  if (state === "attention") {
    return "待检查";
  }
  return "草稿";
}

function selectedDeviceAt(index: number | null) {
  if (index === null || index < 0 || index >= devices.value.length) {
    return null;
  }
  return devices.value[index];
}

async function runBridge<T>(commandName: string, payload: Record<string, unknown> = {}) {
  if (!isTauri()) {
    throw new Error("请在 Tauri 桌面端运行该功能。");
  }

  return invoke<T>("run_bridge_command", {
    commandName,
    payload,
  });
}

async function withBusy<T>(text: string, task: () => Promise<T>) {
  busyText.value = text;
  try {
    return await task();
  } finally {
    busyText.value = "";
  }
}

function persistState() {
  const payload: PersistedState = {
    protocolDir: protocolDir.value,
    outputDir: outputDir.value,
    devices: devices.value,
    pointTableFilenames: pointTableFilenames.value,
    lastGenerateResult: lastGenerateResult.value,
  };
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(payload));
}

function restoreState() {
  const raw = window.localStorage.getItem(STORAGE_KEY);
  if (!raw) {
    return;
  }

  try {
    const parsed = JSON.parse(raw) as Partial<PersistedState>;
    protocolDir.value = parsed.protocolDir ?? protocolDir.value;
    outputDir.value = parsed.outputDir ?? outputDir.value;
    devices.value = Array.isArray(parsed.devices)
      ? parsed.devices.map((device) => ({
          ...device,
          id: device.id || createDeviceId(),
        }))
      : [];
    pointTableFilenames.value = Array.isArray(parsed.pointTableFilenames)
      ? parsed.pointTableFilenames
      : [];
    lastGenerateResult.value = parsed.lastGenerateResult ?? null;
  } catch (error) {
    console.error(error);
    pushToast("历史状态读取失败，已忽略旧数据。", "warning");
  }
}

async function loadWorkspace() {
  try {
    const result = await invoke<WorkspaceDefaults>("workspace_preview_paths");
    workspaceDefaults.value = result;
    if (!protocolDir.value) {
      protocolDir.value = result.protocolDir;
    }
    if (!outputDir.value) {
      outputDir.value = result.outputDir;
    }
  } catch (error) {
    console.error(error);
    pushToast("工作区路径初始化失败。", "warning");
  }
}

async function chooseDirectory(kind: "protocol" | "output") {
  if (!isTauri()) {
    pushToast("目录选择器需要在桌面端运行。");
    return;
  }

  const selected = await openDialog({
    directory: true,
    multiple: false,
    title: kind === "protocol" ? "选择协议目录" : "选择输出目录",
    defaultPath:
      kind === "protocol"
        ? protocolDir.value || workspaceDefaults.value.protocolDir || undefined
        : outputDir.value || workspaceDefaults.value.outputDir || undefined,
  });

  if (typeof selected !== "string") {
    return;
  }

  if (kind === "protocol") {
    protocolDir.value = selected;
    pushToast("协议目录已更新。", "success");
  } else {
    outputDir.value = selected;
    pushToast("输出目录已更新。", "success");
  }
}

async function chooseSourceFile() {
  if (!isTauri()) {
    pushToast("协议文件选择器需要在桌面端运行。");
    return;
  }

  const selected = await openDialog({
    title: "选择协议文件",
    multiple: false,
    defaultPath:
      editorForm.sourcePath || protocolDir.value || workspaceDefaults.value.protocolDir || undefined,
    filters: [
      {
        name: "协议文件",
        extensions: ["xlsx", "csv"],
      },
    ],
  });

  if (typeof selected !== "string") {
    return;
  }

  await applySuggestion(selected, editorMode.value === "edit" ? editorIndex.value : null, true);
}

async function applySuggestion(sourcePath: string, currentIndex: number | null, applyValues: boolean) {
  editorLoading.value = true;
  editorError.value = "";
  try {
    const suggestion = await runBridge<SuggestedDevice>("suggest-device", {
      sourcePath,
      devices: devices.value.map(toBridgeDevice),
      currentIndex,
    });
    editorRecommendation.value = suggestion;

    if (applyValues) {
      editorForm.sourcePath = suggestion.sourcePath;
      editorForm.channelName = suggestion.channelName;
      editorForm.comNo = suggestion.comNo;
      editorForm.rtuName = suggestion.rtuName;
      editorForm.rtuAddress = suggestion.rtuAddress;
      editorForm.rtuProtocol = suggestion.rtuProtocol;
      editorForm.totalPoints = suggestion.totalPoints;
      editorForm.ycPoints = suggestion.ycPoints;
      editorForm.yxPoints = suggestion.yxPoints;
    }
  } catch (error) {
    editorError.value = formatError(error);
  } finally {
    editorLoading.value = false;
  }
}

function resetEditor() {
  Object.assign(editorForm, emptyEditorForm());
  editorRecommendation.value = null;
  editorError.value = "";
  editorIndex.value = null;
  editorLoading.value = false;
}

function openCreateEditor() {
  editorMode.value = "create";
  resetEditor();
  editorOpen.value = true;
}

async function openEditEditor(index: number) {
  const device = selectedDeviceAt(index);
  if (!device) {
    return;
  }

  editorMode.value = "edit";
  resetEditor();
  editorIndex.value = index;
  Object.assign(editorForm, {
    sourcePath: device.sourcePath,
    channelName: device.channelName,
    comNo: device.comNo,
    rtuName: device.rtuName,
    rtuAddress: device.rtuAddress,
    rtuProtocol: device.rtuProtocol,
    totalPoints: device.totalPoints,
    ycPoints: device.ycPoints,
    yxPoints: device.yxPoints,
  });
  editorOpen.value = true;
  await applySuggestion(device.sourcePath, index, false);
}

function closeEditor() {
  editorOpen.value = false;
}

const editorAutoMode = computed(() => {
  const suggestion = editorRecommendation.value;
  if (!suggestion) {
    return null;
  }
  return (
    editorForm.channelName.trim() === suggestion.channelName &&
    editorForm.comNo.trim() === suggestion.comNo &&
    editorForm.rtuAddress.trim() === suggestion.rtuAddress
  );
});

async function saveEditor() {
  editorError.value = "";

  if (!editorForm.sourcePath.trim()) {
    editorError.value = "请先选择协议文件。";
    return;
  }
  if (!editorForm.rtuName.trim()) {
    editorError.value = "RTU 名称不能为空。";
    return;
  }
  if (!editorForm.channelName.trim() || !editorForm.comNo.trim()) {
    editorError.value = "通道名和串口号不能为空。";
    return;
  }
  if (!editorForm.rtuAddress.trim() || !editorForm.rtuProtocol.trim()) {
    editorError.value = "RTU 地址和协议字符串不能为空。";
    return;
  }

  const nextDevice: DeviceItem = {
    id:
      editorMode.value === "edit" && editorIndex.value !== null
        ? devices.value[editorIndex.value].id
        : createDeviceId(),
    sourcePath: editorForm.sourcePath.trim(),
    channelName: editorForm.channelName.trim(),
    comNo: editorForm.comNo.trim(),
    rtuName: editorForm.rtuName.trim(),
    rtuAddress: editorForm.rtuAddress.trim(),
    rtuProtocol: editorForm.rtuProtocol.trim(),
    totalPoints: Number(editorForm.totalPoints || 0),
    ycPoints: Number(editorForm.ycPoints || 0),
    yxPoints: Number(editorForm.yxPoints || 0),
    autoAssignment: Boolean(editorAutoMode.value),
  };

  if (editorMode.value === "edit" && editorIndex.value !== null) {
    const nextDevices = [...devices.value];
    nextDevices[editorIndex.value] = nextDevice;
    devices.value = nextDevices;
    selectedDeviceId.value = nextDevice.id;
    pushToast(`已更新设备 ${nextDevice.rtuName}。`, "success");
  } else {
    devices.value = [...devices.value, nextDevice];
    selectedDeviceId.value = nextDevice.id;
    pushToast(`已新增设备 ${nextDevice.rtuName}。`, "success");
  }

  await refreshPointTablePreview();
  closeEditor();
}

async function deleteSelectedDevice() {
  const index = devices.value.findIndex((device) => device.id === selectedDeviceId.value);
  const device = selectedDeviceAt(index);
  if (!device) {
    pushToast("请先选择一个设备。", "warning");
    return;
  }

  let accepted = true;
  if (isTauri()) {
    accepted = await confirm(`确定删除设备「${device.rtuName}」吗？`, {
      title: "删除设备",
      kind: "warning",
      okLabel: "删除",
      cancelLabel: "取消",
    });
  } else {
    accepted = window.confirm(`确定删除设备「${device.rtuName}」吗？`);
  }

  if (!accepted) {
    return;
  }

  const nextDevices = devices.value.filter((item) => item.id !== device.id);
  devices.value = nextDevices;
  selectedDeviceId.value = nextDevices[0]?.id ?? "";
  await refreshPointTablePreview();
  pushToast(`已删除设备 ${device.rtuName}。`, "success");
}

function moveSelected(offset: number) {
  const index = devices.value.findIndex((device) => device.id === selectedDeviceId.value);
  if (index < 0) {
    pushToast("请先选择一个设备。", "warning");
    return;
  }

  const target = index + offset;
  if (target < 0 || target >= devices.value.length) {
    return;
  }

  const nextDevices = [...devices.value];
  [nextDevices[index], nextDevices[target]] = [nextDevices[target], nextDevices[index]];
  devices.value = nextDevices;
  selectedDeviceId.value = nextDevices[target].id;
  void refreshPointTablePreview();
}

async function importProtocols() {
  if (!protocolDir.value.trim()) {
    pushToast("请先选择协议目录。", "warning");
    return;
  }

  try {
    const result = await withBusy("正在批量导入协议...", () =>
      runBridge<ImportResult>("import-protocols", {
        protocolDir: protocolDir.value,
        devices: devices.value.map(toBridgeDevice),
      }),
    );

    devices.value = hydrateDevices(result.devices, devices.value);
    pointTableFilenames.value = result.pointTableFilenames;

    if (!outputDir.value && result.suggestedOutputDir) {
      outputDir.value = result.suggestedOutputDir;
    }

    if (devices.value.length) {
      selectedDeviceId.value = devices.value[devices.value.length - 1].id;
    }

    if (result.importedCount > 0) {
      pushToast(`已导入 ${result.importedCount} 个协议文件。`, "success");
    } else {
      pushToast("未发现可导入的上位机协议文件。", "warning");
    }
  } catch (error) {
    pushToast(formatError(error), "warning");
  }
}

async function refreshPointTablePreview() {
  if (!devices.value.length) {
    pointTableFilenames.value = [];
    return;
  }

  if (!isTauri()) {
    pointTableFilenames.value = devices.value.map((device) => {
      const filename = deviceFileName(device);
      const dotIndex = filename.lastIndexOf(".");
      const stem = dotIndex >= 0 ? filename.slice(0, dotIndex) : filename;
      return `${stem}_点表.csv`;
    });
    return;
  }

  try {
    const result = await runBridge<PointTablePreviewResult>("preview-point-tables", {
      devices: devices.value.map(toBridgeDevice),
    });
    pointTableFilenames.value = result.pointTableFilenames;
  } catch (error) {
    console.error(error);
  }
}

async function generateConfig() {
  if (!outputDir.value.trim()) {
    pushToast("请先选择输出目录。", "warning");
    return;
  }
  if (!devices.value.length) {
    pushToast("请先添加设备。", "warning");
    return;
  }

  try {
    const result = await withBusy("正在生成配置文件...", () =>
      runBridge<GenerateResult>("generate-config", {
        outputDir: outputDir.value,
        devices: devices.value.map(toBridgeDevice),
      }),
    );

    lastGenerateResult.value = result;
    pointTableFilenames.value = result.pointTableFilenames;
    pushToast("配置与点表已生成。", "success");

    if (isTauri()) {
      await message(
        `配置文件：\n${result.cfgPath}\n\n点表文件数量：${result.pointTables.length}`,
        {
          title: "生成完成",
          kind: "info",
        },
      );
    }
  } catch (error) {
    pushToast(formatError(error), "warning");
  }
}

async function openOutputDirectory() {
  const target = outputDir.value || workspaceDefaults.value.outputDir;
  if (!target) {
    pushToast("输出目录路径不可用。", "warning");
    return;
  }

  try {
    if (!isTauri()) {
      pushToast("桌面模式下会直接打开输出目录。");
      return;
    }
    await openPath(target);
  } catch (error) {
    pushToast(formatError(error), "warning");
  }
}

async function openGeneratedConfig() {
  if (!lastGenerateResult.value?.cfgPath) {
    pushToast("还没有生成配置文件。", "warning");
    return;
  }

  try {
    if (!isTauri()) {
      pushToast("桌面模式下会直接打开配置文件。");
      return;
    }
    await openPath(lastGenerateResult.value.cfgPath);
  } catch (error) {
    pushToast(formatError(error), "warning");
  }
}

const selectedIndex = computed(() =>
  devices.value.findIndex((device) => device.id === selectedDeviceId.value),
);
const totalPoints = computed(() =>
  devices.value.reduce((sum, device) => sum + device.totalPoints, 0),
);
const totalTelemetry = computed(() =>
  devices.value.reduce((sum, device) => sum + device.ycPoints, 0),
);
const totalSignal = computed(() =>
  devices.value.reduce((sum, device) => sum + device.yxPoints, 0),
);
const readyCount = computed(
  () => devices.value.filter((device) => deviceState(device) === "ready").length,
);

watch(
  devices,
  (list) => {
    if (!list.some((device) => device.id === selectedDeviceId.value)) {
      selectedDeviceId.value = list[0]?.id ?? "";
    }
  },
  { deep: true, immediate: true },
);

watch(
  [protocolDir, outputDir, devices, pointTableFilenames, lastGenerateResult],
  () => {
    persistState();
  },
  { deep: true },
);

onMounted(async () => {
  restoreState();
  await loadWorkspace();
});

onBeforeUnmount(() => {
  if (toastTimer) {
    window.clearTimeout(toastTimer);
  }
});
</script>

<template>
  <div class="app-shell">
    <header class="topbar">
      <div class="topbar-copy">
        <h1>协议转换</h1>
        <p>{{ busyText || (devices.length ? `设备 ${devices.length} 台` : "未导入设备") }}</p>
      </div>
      <button class="btn btn-primary" type="button" :disabled="!!busyText" @click="generateConfig">
        {{ busyText || "生成配置" }}
      </button>
    </header>

    <section class="panel">
      <div class="section-head">
        <h2>目录</h2>
        <button class="btn btn-secondary" type="button" :disabled="!!busyText" @click="importProtocols">
          批量导入
        </button>
      </div>

      <div class="path-grid">
        <label class="field-block">
          <span>协议目录</span>
          <div class="path-row">
            <div class="path-value">{{ protocolDir || "请选择协议目录" }}</div>
            <button class="btn btn-secondary" type="button" @click="chooseDirectory('protocol')">
              选择目录
            </button>
          </div>
        </label>

        <label class="field-block">
          <span>输出目录</span>
          <div class="path-row">
            <div class="path-value">{{ outputDir || "请选择输出目录" }}</div>
            <button class="btn btn-secondary" type="button" @click="chooseDirectory('output')">
              选择目录
            </button>
          </div>
        </label>
      </div>
    </section>

    <section class="main-grid">
      <article class="panel">
        <div class="section-head section-head-wrap">
          <h2>设备</h2>
          <div class="panel-actions">
            <button class="btn btn-secondary" type="button" @click="openCreateEditor">
              新增
            </button>
            <button
              class="btn btn-secondary"
              type="button"
              :disabled="selectedIndex < 0"
              @click="openEditEditor(selectedIndex)"
            >
              编辑
            </button>
            <button
              class="btn btn-secondary"
              type="button"
              :disabled="selectedIndex < 0"
              @click="deleteSelectedDevice"
            >
              删除
            </button>
          </div>
        </div>

        <div class="summary-strip">
          <div class="summary-item">
            <span>设备</span>
            <strong>{{ devices.length }}</strong>
          </div>
          <div class="summary-item">
            <span>总点数</span>
            <strong>{{ totalPoints }}</strong>
          </div>
          <div class="summary-item">
            <span>遥测/遥信</span>
            <strong>{{ totalTelemetry }}/{{ totalSignal }}</strong>
          </div>
          <div class="summary-item">
            <span>就绪</span>
            <strong>{{ readyCount }}</strong>
          </div>
        </div>

        <div class="toolbar-row">
          <div class="toolbar-group">
            <button
              class="btn btn-secondary"
              type="button"
              :disabled="selectedIndex <= 0"
              @click="moveSelected(-1)"
            >
              上移
            </button>
            <button
              class="btn btn-secondary"
              type="button"
              :disabled="selectedIndex < 0 || selectedIndex >= devices.length - 1"
              @click="moveSelected(1)"
            >
              下移
            </button>
          </div>
        </div>

        <div v-if="devices.length" class="device-list">
          <button
            v-for="device in devices"
            :key="device.id"
            class="device-row"
            :class="{ selected: device.id === selectedDeviceId }"
            type="button"
            @click="selectedDeviceId = device.id"
          >
            <div class="device-row-main">
              <div class="device-row-title">
                <strong>{{ device.rtuName }}</strong>
                <span class="status-pill" :data-state="deviceState(device)">
                  {{ stateLabel(deviceState(device)) }}
                </span>
              </div>

              <div class="device-meta">
                <span>{{ deviceFileName(device) }}</span>
                <span>{{ device.channelName }}</span>
                <span>{{ device.comNo }}</span>
                <span>地址 {{ device.rtuAddress }}</span>
                <span>{{ device.rtuProtocol }}</span>
              </div>
            </div>

            <div class="device-counts">
              <span>点数 {{ device.totalPoints }}</span>
              <span>遥测 {{ device.ycPoints }}</span>
              <span>遥信 {{ device.yxPoints }}</span>
            </div>
          </button>
        </div>

        <div v-else class="empty-state">
          <strong>暂无设备</strong>
          <p>先批量导入，或手动新增。</p>
        </div>
      </article>

      <aside class="panel">
        <div class="section-head">
          <h2>输出</h2>
        </div>

        <div class="result-fields">
          <div class="result-field">
            <span>配置文件</span>
            <strong>{{ lastGenerateResult?.cfgPath || "未生成" }}</strong>
          </div>
          <div class="result-field">
            <span>输出目录</span>
            <strong>{{ outputDir || "未设置" }}</strong>
          </div>
        </div>

        <div class="result-list">
          <div class="result-list-head">
            <strong>点表文件</strong>
            <span>{{ pointTableFilenames.length }} 个</span>
          </div>
          <p v-if="pointTableFilenames.length === 0">暂无</p>
          <ul v-else>
            <li v-for="filename in pointTableFilenames" :key="filename">{{ filename }}</li>
          </ul>
        </div>

        <div class="result-actions">
          <button
            class="btn btn-secondary"
            type="button"
            :disabled="!lastGenerateResult?.cfgPath"
            @click="openGeneratedConfig"
          >
            打开配置
          </button>
          <button class="btn btn-secondary" type="button" @click="openOutputDirectory">
            打开目录
          </button>
        </div>
      </aside>
    </section>

    <div v-if="editorOpen" class="editor-backdrop" @click.self="closeEditor">
      <section class="editor-shell">
        <div class="section-head">
          <h2>{{ editorMode === "edit" ? "编辑设备" : "新增设备" }}</h2>
          <button class="btn btn-ghost" type="button" @click="closeEditor">
            关闭
          </button>
        </div>

        <div class="editor-grid">
          <label class="editor-field editor-span-2">
            <span>协议文件</span>
            <div class="path-row">
              <div class="path-value">{{ editorForm.sourcePath || "请选择 .xlsx 或 .csv 文件" }}</div>
              <button class="btn btn-secondary" type="button" :disabled="editorLoading" @click="chooseSourceFile">
                {{ editorLoading ? "识别中..." : "选择文件" }}
              </button>
            </div>
          </label>

          <label class="editor-field">
            <span>RTU 名称</span>
            <input v-model="editorForm.rtuName" type="text" placeholder="输入 RTU 名称" />
          </label>

          <label class="editor-field">
            <span>RTU 地址</span>
            <input v-model="editorForm.rtuAddress" type="text" placeholder="例如 01" />
          </label>

          <label class="editor-field">
            <span>通道名</span>
            <input v-model="editorForm.channelName" type="text" placeholder="例如 CH01" />
          </label>

          <label class="editor-field">
            <span>串口号</span>
            <input v-model="editorForm.comNo" type="text" placeholder="例如 COM1" />
          </label>

          <label class="editor-field editor-span-2">
            <span>协议字符串</span>
            <input
              v-model="editorForm.rtuProtocol"
              type="text"
              placeholder="例如 ismartmodbusDCM_71T1,DCM_71T1"
            />
          </label>
        </div>

        <div class="editor-summary">
          <div>
            <span>总点数</span>
            <strong>{{ editorForm.totalPoints }}</strong>
          </div>
          <div>
            <span>遥测</span>
            <strong>{{ editorForm.ycPoints }}</strong>
          </div>
          <div>
            <span>遥信</span>
            <strong>{{ editorForm.yxPoints }}</strong>
          </div>
          <div>
            <span>自动分配</span>
            <strong>
              {{
                editorAutoMode === null
                  ? "待识别"
                  : editorAutoMode
                    ? "是"
                    : "已改手动"
              }}
            </strong>
          </div>
        </div>

        <p v-if="editorRecommendation" class="quiet-note">
          建议：{{ editorRecommendation.channelName }} / {{ editorRecommendation.comNo }} / 地址
          {{ editorRecommendation.rtuAddress }}
        </p>
        <p v-if="editorError" class="error-note">{{ editorError }}</p>

        <div class="editor-actions">
          <button class="btn btn-secondary" type="button" @click="closeEditor">
            取消
          </button>
          <button class="btn btn-primary" type="button" @click="saveEditor">
            保存设备
          </button>
        </div>
      </section>
    </div>

    <transition name="toast-fade">
      <div v-if="toast" class="toast" :data-kind="toast.kind">
        {{ toast.text }}
      </div>
    </transition>
  </div>
</template>
