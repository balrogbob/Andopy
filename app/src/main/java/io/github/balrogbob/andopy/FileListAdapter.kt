package io.github.balrogbob.andopy

import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.ImageView
import android.widget.TextView
import androidx.recyclerview.widget.RecyclerView
import java.io.File

/** Lists one folder of the workspace in the navigation drawer. */
class FileListAdapter(
    private val onClick: (File) -> Unit,
    private val onLongClick: (File) -> Unit,
) : RecyclerView.Adapter<FileListAdapter.Holder>() {

    /** A null entry is the ".." row. */
    private var items: List<File?> = emptyList()
    private var parent: File? = null
    var highlighted: File? = null
        set(value) {
            field = value
            notifyDataSetChanged()
        }

    fun show(dir: File, root: File) {
        val children = dir.listFiles()
            ?.filter { !it.name.startsWith(".") && it.name != "__pycache__" }
            ?.sortedWith(compareBy<File>({ !it.isDirectory }, { it.name.lowercase() }))
            ?: emptyList()
        parent = if (dir.canonicalPath != root.canonicalPath) dir.parentFile else null
        items = if (parent != null) listOf<File?>(null) + children else children
        notifyDataSetChanged()
    }

    override fun getItemCount() = items.size

    override fun onCreateViewHolder(group: ViewGroup, viewType: Int): Holder =
        Holder(LayoutInflater.from(group.context).inflate(R.layout.item_file, group, false))

    override fun onBindViewHolder(holder: Holder, position: Int) {
        val file = items[position]
        if (file == null) {
            holder.name.text = ".."
            holder.icon.setImageResource(R.drawable.ic_folder_up)
            holder.itemView.setOnClickListener { parent?.let(onClick) }
            holder.itemView.setOnLongClickListener(null)
            holder.itemView.isActivated = false
            return
        }
        holder.name.text = file.name
        holder.icon.setImageResource(if (file.isDirectory) R.drawable.ic_folder else R.drawable.ic_file)
        holder.itemView.isActivated = file == highlighted
        holder.itemView.setOnClickListener { onClick(file) }
        holder.itemView.setOnLongClickListener {
            onLongClick(file)
            true
        }
    }

    class Holder(view: View) : RecyclerView.ViewHolder(view) {
        val icon: ImageView = view.findViewById(R.id.icon)
        val name: TextView = view.findViewById(R.id.name)
    }
}
