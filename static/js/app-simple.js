const { createApp, ref } = Vue;

createApp({
    setup() {
        const message = ref('Bonjour Vue!');
        
        return {
            message
        };
    },
    
    template: `
        <div>
            <h1>{{ message }}</h1>
            <p>Test de l'application Vue</p>
        </div>
    `
}).mount('#app');