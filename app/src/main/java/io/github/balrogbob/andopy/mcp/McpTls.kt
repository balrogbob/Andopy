package io.github.balrogbob.andopy.mcp

import android.content.Context
import android.util.Base64
import org.bouncycastle.asn1.x500.X500Name
import org.bouncycastle.asn1.x509.BasicConstraints
import org.bouncycastle.asn1.x509.ExtendedKeyUsage
import org.bouncycastle.asn1.x509.Extension
import org.bouncycastle.asn1.x509.GeneralName
import org.bouncycastle.asn1.x509.GeneralNames
import org.bouncycastle.asn1.x509.KeyPurposeId
import org.bouncycastle.asn1.x509.KeyUsage
import org.bouncycastle.cert.jcajce.JcaX509CertificateConverter
import org.bouncycastle.cert.jcajce.JcaX509ExtensionUtils
import org.bouncycastle.cert.jcajce.JcaX509v3CertificateBuilder
import org.bouncycastle.operator.jcajce.JcaContentSignerBuilder
import java.io.File
import java.math.BigInteger
import java.security.KeyFactory
import java.security.KeyPair
import java.security.KeyPairGenerator
import java.security.KeyStore
import java.security.MessageDigest
import java.security.PrivateKey
import java.security.SecureRandom
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate
import java.security.spec.PKCS8EncodedKeySpec
import java.util.Date
import javax.net.ssl.KeyManagerFactory
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLServerSocketFactory

/**
 * HTTPS for the MCP server, because clients such as Claude Code require https:// URLs.
 *
 * Andopy creates its own small certificate authority once per install. The user trusts that
 * CA on their computer (for Claude Code: NODE_EXTRA_CA_CERTS). Each time the server starts,
 * a fresh server certificate signed by the CA is issued for the device's current addresses,
 * so changing Wi-Fi networks never requires trusting anything new.
 *
 * The CA key never leaves the app's private storage.
 */
object McpTls {
    private const val CA_KEY = "mcp_ca_key.der"
    private const val CA_CERT = "mcp_ca_cert.der"
    private const val CA_YEARS = 10L
    private const val LEAF_DAYS = 365L
    private val random = SecureRandom()

    /** Creates the server socket factory, issuing a certificate for [hosts] (IP addresses). */
    fun serverSocketFactory(context: Context, hosts: List<String>): SSLServerSocketFactory {
        val (caKey, caCert) = loadOrCreateCa(context)
        val leafKeys = rsaKeyPair()
        val leaf = issueServerCert(leafKeys, caKey, caCert, hosts)

        val password = CharArray(0)
        val keyStore = KeyStore.getInstance(KeyStore.getDefaultType()).apply {
            load(null, null)
            setKeyEntry("andopy", leafKeys.private, password, arrayOf(leaf, caCert))
        }
        val kmf = KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm())
        kmf.init(keyStore, password)
        val ssl = SSLContext.getInstance("TLS")
        ssl.init(kmf.keyManagers, null, random)
        return ssl.serverSocketFactory
    }

    /** The CA certificate in PEM form, for the user to save on their computer. */
    fun caPem(context: Context): String {
        val cert = loadOrCreateCa(context).second
        val b64 = Base64.encodeToString(cert.encoded, Base64.NO_WRAP).chunked(64).joinToString("\n")
        return "-----BEGIN CERTIFICATE-----\n$b64\n-----END CERTIFICATE-----\n"
    }

    /** SHA-256 fingerprint of the CA certificate, e.g. "AB:CD:…", for checking it was copied intact. */
    fun caFingerprint(context: Context): String {
        val digest = MessageDigest.getInstance("SHA-256").digest(loadOrCreateCa(context).second.encoded)
        return digest.joinToString(":") { "%02X".format(it) }
    }

    /** Forgets the CA, so clients must trust a new one. */
    fun resetCa(context: Context) {
        synchronized(this) {
            File(context.filesDir, CA_KEY).delete()
            File(context.filesDir, CA_CERT).delete()
        }
    }

    private fun loadOrCreateCa(context: Context): Pair<PrivateKey, X509Certificate> = synchronized(this) {
        val keyFile = File(context.filesDir, CA_KEY)
        val certFile = File(context.filesDir, CA_CERT)
        if (keyFile.isFile && certFile.isFile) {
            try {
                val key = KeyFactory.getInstance("RSA").generatePrivate(PKCS8EncodedKeySpec(keyFile.readBytes()))
                val cert = CertificateFactory.getInstance("X.509")
                    .generateCertificate(certFile.inputStream()) as X509Certificate
                return key to cert
            } catch (e: Exception) {
                // Damaged files: make a new CA below.
            }
        }
        val keys = rsaKeyPair()
        val name = X500Name("CN=Andopy MCP local CA ${randomSerial().toString(16).take(8)},O=Andopy")
        val now = System.currentTimeMillis()
        val builder = JcaX509v3CertificateBuilder(
            name, randomSerial(), Date(now - DAY_MS), Date(now + CA_YEARS * 365 * DAY_MS), name, keys.public,
        )
        val ext = JcaX509ExtensionUtils()
        builder.addExtension(Extension.basicConstraints, true, BasicConstraints(0))
        builder.addExtension(Extension.keyUsage, true, KeyUsage(KeyUsage.keyCertSign or KeyUsage.cRLSign))
        builder.addExtension(Extension.subjectKeyIdentifier, false, ext.createSubjectKeyIdentifier(keys.public))
        val cert = sign(builder, keys.private)

        keyFile.writeBytes(keys.private.encoded)
        certFile.writeBytes(cert.encoded)
        return keys.private to cert
    }

    private fun issueServerCert(keys: KeyPair, caKey: PrivateKey, caCert: X509Certificate, hosts: List<String>): X509Certificate {
        val now = System.currentTimeMillis()
        val builder = JcaX509v3CertificateBuilder(
            caCert, randomSerial(), Date(now - DAY_MS), Date(now + LEAF_DAYS * DAY_MS),
            X500Name("CN=Andopy MCP server,O=Andopy"), keys.public,
        )
        val names = buildList {
            add(GeneralName(GeneralName.dNSName, "localhost"))
            for (h in (hosts + "127.0.0.1").distinct()) add(GeneralName(GeneralName.iPAddress, h))
        }
        val ext = JcaX509ExtensionUtils()
        builder.addExtension(Extension.basicConstraints, true, BasicConstraints(false))
        builder.addExtension(Extension.keyUsage, true, KeyUsage(KeyUsage.digitalSignature or KeyUsage.keyEncipherment))
        builder.addExtension(Extension.extendedKeyUsage, false, ExtendedKeyUsage(KeyPurposeId.id_kp_serverAuth))
        builder.addExtension(Extension.subjectAlternativeName, false, GeneralNames(names.toTypedArray()))
        builder.addExtension(Extension.subjectKeyIdentifier, false, ext.createSubjectKeyIdentifier(keys.public))
        builder.addExtension(Extension.authorityKeyIdentifier, false, ext.createAuthorityKeyIdentifier(caCert))
        return sign(builder, caKey)
    }

    private fun sign(builder: JcaX509v3CertificateBuilder, key: PrivateKey): X509Certificate {
        // No explicit provider: use the platform's own Signature and CertificateFactory.
        val signer = JcaContentSignerBuilder("SHA256withRSA").build(key)
        return JcaX509CertificateConverter().getCertificate(builder.build(signer))
    }

    private fun rsaKeyPair(): KeyPair =
        KeyPairGenerator.getInstance("RSA").apply { initialize(2048, random) }.generateKeyPair()

    private fun randomSerial() = BigInteger(64, random).abs().add(BigInteger.ONE)

    private const val DAY_MS = 24L * 60 * 60 * 1000
}
