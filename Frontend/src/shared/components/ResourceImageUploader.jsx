"use client";

import { useEffect, useId, useRef, useState } from "react";
import { AlertTriangle, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { extractApiErrorText } from "@/shared/services/apiClient";
import HelpTip from "@/shared/components/HelpTip";

const MAX_SIZE = 5 * 1024 * 1024;
const ACCEPTED_TYPES = ["image/jpeg", "image/png", "image/gif", "image/webp"];

function ImageChangeWarningModal({ pendingAction, message, onCancel, onConfirm }) {
  const titleId = useId();
  const descriptionId = useId();

  useEffect(() => {
    if (!pendingAction) return undefined;
    const handleKeyDown = (event) => {
      if (event.key === "Escape") onCancel();
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [pendingAction, onCancel]);

  if (!pendingAction) return null;

  const isRemove = pendingAction.type === "remove";

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-xs"
      onClick={onCancel}
    >
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={descriptionId}
        onClick={(event) => event.stopPropagation()}
        className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl border border-gray-100 animate-in fade-in zoom-in-95 duration-150"
      >
        <div className="flex items-center justify-between pb-4 border-b border-gray-100">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-full bg-amber-100 text-amber-700 flex items-center justify-center shrink-0">
              <AlertTriangle className="w-5 h-5" aria-hidden="true" />
            </div>
            <div>
              <h3 id={titleId} className="font-bold text-gray-900 text-base">
                {isRemove ? "Confirmar eliminación de imagen" : "Confirmar cambio de imagen"}
              </h3>
              <p className="text-xs text-gray-500 font-medium">Advertencia de publicación</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onCancel}
            aria-label="Cerrar advertencia"
            className="text-gray-400 hover:text-gray-600 p-1 rounded-lg hover:bg-gray-100 transition-colors cursor-pointer"
          >
            <X className="w-5 h-5" aria-hidden="true" />
          </button>
        </div>

        <div className="mt-4 space-y-4">
          <div
            id={descriptionId}
            className="rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-xs leading-relaxed text-amber-900"
          >
            {message}
          </div>
          {!isRemove && pendingAction.file?.name && (
            <p className="text-xs text-gray-500 truncate">
              Archivo seleccionado: <span className="font-medium text-gray-700">{pendingAction.file.name}</span>
            </p>
          )}
        </div>

        <div className="flex items-center justify-end gap-2 pt-5">
          <Button
            type="button"
            variant="outline"
            onClick={onCancel}
            className="rounded-xl border-gray-200 text-gray-700 text-xs hover:bg-gray-50 cursor-pointer"
          >
            Cancelar
          </Button>
          <Button
            type="button"
            onClick={onConfirm}
            className="rounded-xl bg-amber-600 hover:bg-amber-700 text-white text-xs font-medium px-4 cursor-pointer"
          >
            Continuar
          </Button>
        </div>
      </div>
    </div>
  );
}

export function ResourceImageUploader({
  value,
  alt,
  resourceId,
  uploadImage,
  deleteImage,
  onImageChange,
  onPendingFileChange,
  // Si se indica, se pide confirmación antes de cambiar la imagen de un
  // recurso ya guardado (por ejemplo, porque eso lo despublica).
  confirmChange,
  // Recibe el recurso completo devuelto por el Backend tras subir o borrar.
  onRecordChange,
}) {
  const inputRef = useRef(null);
  const objectUrlRef = useRef(null);
  const [preview, setPreview] = useState(value || null);
  const [broken, setBroken] = useState(false);
  const [selectedFile, setSelectedFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [pendingAction, setPendingAction] = useState(null);

  useEffect(() => {
    if (!objectUrlRef.current) {
      setPreview(value || null);
      setBroken(false);
    }
  }, [value]);

  useEffect(() => () => {
    if (objectUrlRef.current) URL.revokeObjectURL(objectUrlRef.current);
  }, []);

  const performUpload = async (file) => {
    if (objectUrlRef.current) URL.revokeObjectURL(objectUrlRef.current);
    const objectUrl = URL.createObjectURL(file);
    objectUrlRef.current = objectUrl;
    setPreview(objectUrl);
    setBroken(false);
    setSelectedFile(file);
    onPendingFileChange?.(file);
    if (resourceId && uploadImage) {
      setUploading(true);
      try {
        const updated = await uploadImage(resourceId, file);
        URL.revokeObjectURL(objectUrl);
        objectUrlRef.current = null;
        setPreview(updated.url_image || null);
        setSelectedFile(null);
        onImageChange?.(updated.url_image || null);
        onRecordChange?.(updated);
        onPendingFileChange?.(null);
      } catch (err) {
        setError(imageErrorMessage(err));
      } finally {
        setUploading(false);
      }
    }
  };

  const performRemove = async () => {
    setUploading(true);
    setError("");
    try {
      const updated = await deleteImage(resourceId);
      setPreview(updated.url_image || null);
      setSelectedFile(null);
      onImageChange?.(updated.url_image || null);
      onRecordChange?.(updated);
    } catch (err) {
      setError(imageErrorMessage(err));
    } finally {
      setUploading(false);
    }
  };

  const selectFile = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setError("");
    if (!ACCEPTED_TYPES.includes(file.type)) {
      setError("Formato no permitido. Usa JPEG, PNG, GIF o WebP.");
      return;
    }
    if (file.size > MAX_SIZE) {
      setError("La imagen supera el tamaño máximo permitido (5 MB).");
      return;
    }
    if (resourceId && uploadImage && confirmChange) {
      setPendingAction({ type: "upload", file });
      return;
    }
    await performUpload(file);
  };

  const remove = async () => {
    if (!resourceId) {
      if (objectUrlRef.current) URL.revokeObjectURL(objectUrlRef.current);
      objectUrlRef.current = null;
      setPreview(null);
      setSelectedFile(null);
      onPendingFileChange?.(null);
      onImageChange?.(null);
      return;
    }
    if (confirmChange) {
      setPendingAction({ type: "remove" });
      return;
    }
    await performRemove();
  };

  const confirmPendingAction = async () => {
    const action = pendingAction;
    setPendingAction(null);
    if (!action) return;
    if (action.type === "upload") {
      await performUpload(action.file);
    } else if (action.type === "remove") {
      await performRemove();
    }
  };

  return (
    <div className="space-y-2">
      <input ref={inputRef} type="file" accept="image/jpeg,image/png,image/gif,image/webp" onChange={selectFile} className="hidden" />
      <div className="flex items-center gap-4">
        {preview && !broken ? (
          <img src={preview} alt={alt} onError={() => setBroken(true)} className="h-24 w-24 rounded-lg object-cover" />
        ) : (
          <div className="flex h-24 w-24 items-center justify-center rounded-lg bg-slate-100 text-xs text-slate-400">Sin imagen</div>
        )}
        <div className="min-w-0 text-xs">
          <button type="button" disabled={uploading} onClick={() => inputRef.current?.click()} className="rounded-lg border px-3 py-2 font-semibold">
            {preview ? "Reemplazar" : "Seleccionar imagen"}
          </button>
          {(selectedFile || preview) && (
            <button type="button" disabled={uploading} onClick={remove} className="ml-2 rounded-lg border border-rose-200 px-3 py-2 font-semibold text-rose-700">
              Eliminar
            </button>
          )}
          <HelpTip text="Formatos JPG, PNG, GIF o WEBP. La imagen se muestra en el portal público." className="ml-2" />
          {selectedFile && <p className="mt-2 truncate text-slate-600">{selectedFile.name} · {(selectedFile.size / 1024 / 1024).toFixed(2)} MB</p>}
          {uploading && <p className="mt-2 text-slate-500">Subiendo imagen…</p>}
        </div>
      </div>
      {error && <p className="text-xs text-rose-600">{error}</p>}
      <ImageChangeWarningModal
        pendingAction={pendingAction}
        message={confirmChange}
        onCancel={() => setPendingAction(null)}
        onConfirm={confirmPendingAction}
      />
    </div>
  );
}

export function imageErrorMessage(error) {
  if (error?.status === 401) return "La sesión expiró. Inicia sesión nuevamente.";
  if (error?.status === 403) return "No autorizado.";
  if (error?.status === 404) return "La ficha no existe o fue eliminada.";
  if (error?.status === 415) return "Revisa el tipo de envío de la imagen.";
  if (error?.status === 503) return "Servicio de imágenes no disponible. Inténtalo nuevamente.";
  if (error?.status === 400) {
    return extractApiErrorText(error?.data?.image)
      || extractApiErrorText(error?.data?.detail || error?.data?.message)
      || "Archivo de imagen inválido.";
  }
  return error?.message || "No se pudo procesar la imagen.";
}
