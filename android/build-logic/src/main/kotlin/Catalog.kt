import org.gradle.api.Project
import org.gradle.api.artifacts.VersionCatalog
import org.gradle.api.artifacts.VersionCatalogsExtension
import org.gradle.kotlin.dsl.getByType

internal val Project.catalog: VersionCatalog
    get() = extensions.getByType<VersionCatalogsExtension>().named("libs")

internal fun Project.catalogInt(name: String): Int = catalog.findVersion(name).get().requiredVersion.toInt()

internal fun Project.catalogString(name: String): String = catalog.findVersion(name).get().requiredVersion
