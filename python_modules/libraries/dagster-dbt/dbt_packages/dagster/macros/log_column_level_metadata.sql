{% macro log_column_level_metadata(enable_parent_relation_metadata_collection=true) %}
    {#/* This macro should only be run in the context of a `dagster-dbt` invocation. */#}
    {%- set is_dagster_dbt_cli = env_var('DAGSTER_DBT_CLI', '') == 'true' -%}

    {%- if execute and is_dagster_dbt_cli -%}
        {#/* Retrieve the column metadata of the current node. */#}
        {%- set columns = adapter.get_columns_in_relation(this) -%}
        {%- set column_schema = {} -%}

        {% for column in columns %}
            {%- set serializable_column = {column.name: {'data_type': column.data_type}} -%}
            {%- set _ = column_schema.update(serializable_column) -%}
        {%- endfor -%}

        {#/*
            For column level lineage, retrieve the column metadata of the current node's parents.
            The parents are defined by the current node's dbt refs and sources.
        */#}
        {%- set parent_relations = [] -%}

        {%- for ref_args in model.refs -%}
            {%- set ref_relation = ref(ref_args['name'], package=ref_args.get('package'), version=ref_args.get('version')) -%}
            {#/* Ephemeral models are inlined as CTEs and have no relation in the warehouse. */#}
            {%- if not ref_relation.is_cte -%}
                {%- set _ = parent_relations.append(ref_relation) -%}
            {%- endif -%}
        {%- endfor -%}

        {%- for source_args in model.sources -%}
            {%- set source_name, table_name = source_args -%}
            {%- set source_relation = source(source_name, table_name) -%}
            {%- set _ = parent_relations.append(source_relation) -%}
        {%- endfor -%}

        {#/*
            Ephemeral parents are inlined as CTEs, so collect the relations they select from
            instead. The loop picks up ephemeral grandparents appended while it runs.
        */#}
        {%- set ephemeral_parent_ids = [] -%}
        {%- for parent_unique_id in model.depends_on.nodes -%}
            {%- set parent_node = graph.nodes.get(parent_unique_id) -%}
            {%- if parent_node and parent_node.resource_type == 'model' and parent_node.config.materialized == 'ephemeral' -%}
                {%- set _ = ephemeral_parent_ids.append(parent_unique_id) -%}
            {%- endif -%}
        {%- endfor -%}

        {#/* Rendered names, to skip ancestors reached more than once. */#}
        {%- set parent_relation_names = [] -%}
        {%- for parent_relation in parent_relations -%}
            {%- set _ = parent_relation_names.append(parent_relation.render()) -%}
        {%- endfor -%}

        {%- for ephemeral_parent_id in ephemeral_parent_ids -%}
            {%- for parent_unique_id in graph.nodes[ephemeral_parent_id].depends_on.nodes -%}
                {%- set parent_node = graph.nodes.get(parent_unique_id) or graph.sources.get(parent_unique_id) -%}
                {%- if not parent_node -%}
                {%- elif parent_node.resource_type == 'model' and parent_node.config.materialized == 'ephemeral' -%}
                    {%- if parent_unique_id not in ephemeral_parent_ids -%}
                        {%- set _ = ephemeral_parent_ids.append(parent_unique_id) -%}
                    {%- endif -%}
                {%- elif parent_node.resource_type in ['model', 'seed', 'snapshot', 'source'] -%}
                    {%- set parent_relation = api.Relation.create(
                        database=parent_node.database,
                        schema=parent_node.schema,
                        identifier=parent_node.identifier if parent_node.resource_type == 'source' else parent_node.alias,
                    ) -%}
                    {%- if parent_relation.render() not in parent_relation_names -%}
                        {%- set _ = parent_relation_names.append(parent_relation.render()) -%}
                        {%- set _ = parent_relations.append(parent_relation) -%}
                    {%- endif -%}
                {%- endif -%}
            {%- endfor -%}
        {%- endfor -%}

        {#/*
            Return a structured log of
            {
                "relation_name": str,
                "columns": {
                    <column_name>: {
                        "data_type": str
                    }
                },
                "parents": {
                    <relation_name>: {
                        "columns": {
                            <column_name>: {
                                "data_type": str
                            }
                        }
                    }
                }
            }

            If `enable_parent_relation_metadata_collection` is set to `false`, the structured log
            will only contain the current node's column metadata.
        */#}
        {%- set structured_log = {'relation_name': this.render(), 'columns': column_schema} -%}

        {%- if enable_parent_relation_metadata_collection -%}
            {%- set _ = structured_log.update({'parents': {}}) -%}

            {%- for parent_relation in parent_relations -%}
                {%- set parent_relation_columns = adapter.get_columns_in_relation(parent_relation) -%}
                {%- set parent_relation_column_schema = {} -%}

                {%- for column in parent_relation_columns -%}
                    {%- set serializable_column = {column.name: {'data_type': column.data_type}} -%}
                    {%- set _ = parent_relation_column_schema.update(serializable_column) -%}
                {%- endfor -%}

                {%- set structured_parent_relation_metadata = {parent_relation.render(): {'columns': parent_relation_column_schema}} -%}
                {%- set _ = structured_log['parents'].update(structured_parent_relation_metadata) -%}
            {%- endfor -%}
        {%- endif -%}

        {%- do log(tojson(structured_log), info=true) -%}
    {%- endif -%}
{% endmacro %}
