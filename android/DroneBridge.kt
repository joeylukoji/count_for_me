// Squelette d'intégration DJI Mobile SDK V5 (à compiler dans un projet Android avec dji-sdk-v5-aircraft).
// Vérifier d'abord la compatibilité du modèle (Mini 3 / Mini 3 Pro), de la RC et du firmware.
package com.countsforme.drone

import dji.sdk.keyvalue.key.FlightControllerKey
import dji.sdk.keyvalue.key.KeyTools
import dji.v5.manager.KeyManager
import dji.v5.manager.datacenter.MediaDataCenter
import okhttp3.*
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.asRequestBody
import java.io.File

class DroneBridge(private val apiBase: String) {
    private val http = OkHttpClient()

    fun telemetry(): Triple<Double?, Double?, Double?> {
        val loc = KeyManager.getInstance().getValue(KeyTools.createKey(FlightControllerKey.KeyAircraftLocation3D))
        return Triple(loc?.latitude, loc?.longitude, loc?.altitude)
    }

    fun mediaManager() = MediaDataCenter.getInstance().mediaManager // pull des médias après mission

    /** Envoie un média téléchargé du drone vers le backend, avec la télémétrie disponible. */
    fun upload(missionId: Int, file: File, kind: String) {
        val (lat, lon, alt) = telemetry()
        val body = MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("mission", missionId.toString())
            .addFormDataPart("kind", kind)
            .apply { lat?.let { addFormDataPart("lat", "$it") }; lon?.let { addFormDataPart("lon", "$it") }; alt?.let { addFormDataPart("altitude", "$it") } }
            .addFormDataPart("file", file.name, file.asRequestBody("application/octet-stream".toMediaType()))
            .build()
        http.newCall(Request.Builder().url("$apiBase/api/media/").post(body).build()).execute().close()
    }
}
