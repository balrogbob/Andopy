package io.github.balrogbob.andopy.export

import org.bouncycastle.asn1.x500.X500Name
import org.bouncycastle.cert.jcajce.JcaX509CertificateConverter
import org.bouncycastle.cert.jcajce.JcaX509v3CertificateBuilder
import org.bouncycastle.operator.jcajce.JcaContentSignerBuilder
import java.io.File
import java.math.BigInteger
import java.security.KeyPairGenerator
import java.security.KeyStore
import java.security.MessageDigest
import java.security.PrivateKey
import java.security.SecureRandom
import java.security.cert.X509Certificate
import java.util.Date

/**
 * The key exported apps are signed with. Android only installs an update of an app signed with the
 * same key, so one key is made per user and kept (a PKCS#12 file); the user can save a copy, or use
 * their own .p12 key instead.
 */
class SigningKey(val privateKey: PrivateKey, val certificate: X509Certificate) {

    /** SHA-256 of the certificate, as apksigner and Play show it. */
    val fingerprint: String
        get() = MessageDigest.getInstance("SHA-256").digest(certificate.encoded).joinToString(":") { "%02X".format(it) }

    fun save(file: File, password: String = DEFAULT_PASSWORD) {
        val store = KeyStore.getInstance("PKCS12")
        store.load(null, null)
        store.setKeyEntry(ALIAS, privateKey, password.toCharArray(), arrayOf(certificate))
        file.parentFile?.mkdirs()
        val tmp = File(file.path + ".tmp")
        tmp.outputStream().use { store.store(it, password.toCharArray()) }
        if (!tmp.renameTo(file)) {
            file.delete()
            tmp.renameTo(file)
        }
    }

    companion object {
        const val DEFAULT_PASSWORD = "andopy"
        private const val ALIAS = "andopy"

        /** Reads a PKCS#12 key file; uses its first key when [alias] is null. */
        fun load(file: File, password: String = DEFAULT_PASSWORD, alias: String? = null): SigningKey {
            val store = KeyStore.getInstance("PKCS12")
            file.inputStream().use { store.load(it, password.toCharArray()) }
            val name = alias ?: store.aliases().toList().firstOrNull { store.isKeyEntry(it) }
                ?: throw IllegalArgumentException("${file.name} holds no key.")
            val key = store.getKey(name, password.toCharArray()) as? PrivateKey
                ?: throw IllegalArgumentException("${file.name} holds no private key named $name.")
            val cert = store.getCertificate(name) as? X509Certificate
                ?: throw IllegalArgumentException("${file.name} holds no certificate for $name.")
            return SigningKey(key, cert)
        }

        /** The key in [file], made first if there is none. */
        fun loadOrCreate(file: File, owner: String = "Andopy user"): SigningKey {
            if (file.isFile) return load(file)
            return create(owner).also { it.save(file) }
        }

        /** A new RSA key with a self-signed certificate valid for 30 years. */
        fun create(owner: String): SigningKey {
            val keys = KeyPairGenerator.getInstance("RSA").apply { initialize(3072, SecureRandom()) }.generateKeyPair()
            val name = X500Name("CN=" + owner.replace(Regex("[,=+<>#;\"\\\\]"), " ").trim().ifEmpty { "Andopy user" } + ", O=Andopy")
            val now = System.currentTimeMillis()
            val builder = JcaX509v3CertificateBuilder(
                name,
                BigInteger(64, SecureRandom()).abs().add(BigInteger.ONE),
                Date(now - 24 * 3600 * 1000L),
                Date(now + 30L * 365 * 24 * 3600 * 1000),
                name,
                keys.public,
            )
            val signer = JcaContentSignerBuilder("SHA256withRSA").build(keys.private)
            val cert = JcaX509CertificateConverter().getCertificate(builder.build(signer))
            return SigningKey(keys.private, cert)
        }
    }
}
